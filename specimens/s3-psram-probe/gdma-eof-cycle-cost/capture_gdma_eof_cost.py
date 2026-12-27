#!/usr/bin/env python3
"""Capture callback-body CCOUNT intervals with pointer sampling on and off."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import statistics
import sys
from typing import Any

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
PROGRESS_PROJECT = PROJECT.parent / "gdma-eof-progress"
sys.path.insert(0, str(PROGRESS_PROJECT))
SPEC = importlib.util.spec_from_file_location(
    "s3_gdma_eof_progress_capture_for_cost", 
    PROGRESS_PROJECT / "capture_gdma_eof_progress.py",
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load the validated GDMA callback-progress capture helper")
CAPTURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CAPTURE)

CAPTURE.MODE = "gdma-eof-cycle-cost"
CAPTURE.PROFILE = "s3-gdma-eof-cycle-cost-0.1.0"
SAMPLE_LIMIT = 16
MAX_CYCLE_DELTA = 10_000_000


def validate_and_attach_cycle_measurements(receipt: dict[str, Any]) -> dict[str, Any]:
    runs = receipt.get("runs")
    if not isinstance(runs, list):
        raise ValueError("capture receipt has no run list")
    for run in runs:
        if not isinstance(run, dict):
            raise ValueError("capture run is not an object")
        records = run.get("raw_probe_records")
        if not isinstance(records, list):
            run["cycle_measurement_result"] = "INCONCLUSIVE"
            run["cycle_measurement_reason"] = "raw probe record list is missing"
            run["result"] = "INCONCLUSIVE"
            continue
        cycle_records = [item for item in records
                         if isinstance(item, dict) and item.get("type") == "callback_cycles"]
        by_ordinal: dict[int, dict[str, Any]] = {}
        reason = None
        for item in cycle_records:
            ordinal = item.get("ordinal")
            cycles = item.get("cycles")
            if type(ordinal) is not int or not 1 <= ordinal <= SAMPLE_LIMIT:
                reason = "cycle record ordinal is outside the bounded callback range"
                break
            if ordinal in by_ordinal:
                reason = "duplicate cycle record ordinal"
                break
            if type(cycles) is not int or not 0 <= cycles <= MAX_CYCLE_DELTA:
                reason = "cycle delta is not a bounded uint32-like value"
                break
            if item.get("counter") != "esp_cpu_get_cycle_count" or item.get("interval") != \
                    "callback-entry-to-after-observer":
                reason = "cycle record timing contract differs from the registered specimen"
                break
            if item.get("trial") != run.get("trial") or item.get("observer_mode") != \
                    run.get("observer_mode"):
                reason = "cycle record condition differs from its run receipt"
                break
            by_ordinal[ordinal] = item

        completion = run.get("completion", {})
        expected_count = SAMPLE_LIMIT if run.get("transfer_result") == "PASS" else None
        if reason is None and (len(by_ordinal) != expected_count or
                               set(by_ordinal) != set(range(1, SAMPLE_LIMIT + 1))):
            reason = "cycle sample count is incomplete or has an unexpected overflow"
        if reason is None and (completion.get("callback_cycle_sample_count") != SAMPLE_LIMIT or
                               completion.get("callback_cycle_overflow") != 0):
            reason = "target cycle counter sample/overflow receipt is inconsistent"

        if reason is not None:
            run["cycle_measurement_result"] = "INCONCLUSIVE"
            run["cycle_measurement_reason"] = reason
            if run.get("transfer_result") == "PASS":
                run["result"] = "INCONCLUSIVE"
            continue

        ordered = [by_ordinal[index] for index in range(1, SAMPLE_LIMIT + 1)]
        deltas = [item["cycles"] for item in ordered]
        run["cycle_measurement_result"] = "PASS"
        run["callback_cycle_measurement"] = {
            "counter": "esp_cpu_get_cycle_count",
            "interval": "callback-entry-to-after-observer",
            "sample_count": len(deltas),
            "minimum_cycles": min(deltas),
            "median_cycles": statistics.median(deltas),
            "maximum_cycles": max(deltas),
            "ordered_samples": [
                {"callback_ordinal": index + 1, "cycles": cycles}
                for index, cycles in enumerate(deltas)
            ],
        }

    result_counts = Counter(run.get("result") for run in runs)
    if runs and result_counts == Counter({"PASS": len(runs)}):
        receipt["result"] = "PASS"
    elif any(run.get("result") == "FAIL" for run in runs):
        receipt["result"] = "FAIL"
    elif runs and all(run.get("result") == "NOT-RUN" for run in runs):
        receipt["result"] = "NOT-RUN"
    else:
        receipt["result"] = "INCONCLUSIVE"
    receipt["cycle_measurement_contract"] = (
        "CCOUNT is read at callback entry and immediately after the optional bounded pointer "
        "snapshot. Both observer arms execute the two counter reads and store one delta per "
        "RX_DONE callback. The interval includes the observer branch and snapshot stores; it "
        "excludes interrupt-dispatch time before the entry read and callback work after the exit read."
    )
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-id", choices=("S3-A", "S3-B"), required=True)
    parser.add_argument("--identity-map", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        raise SystemExit("repetitions must be 1 through 10")
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite capture receipt: {args.output}")
    receipt = CAPTURE.capture(args.board_id, args.identity_map, args.output, args.repetitions)
    receipt = validate_and_attach_cycle_measurements(receipt)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"board_id": receipt["board_id"], "result": receipt["result"],
                      "runs": len(receipt.get("runs", [])), "output": str(args.output)},
                     sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
