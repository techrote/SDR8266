#!/usr/bin/env python3
"""Supplement the frozen analyzer's omitted pair-order summary field."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_rawburst019_bootmode as frozen_analyzer  # noqa: E402
from preregister_rawburst019_bootmode import _canonical_source_sha256  # noqa: E402
from rawburst019_bootmode_common import read_json, write_checkpoint  # noqa: E402


def add_pair_order(decoded: dict[str, Any], schedule_row: dict[str, Any]
                   ) -> dict[str, Any]:
    """Carry preregistered display metadata into the frozen capture summary."""
    pair_order = schedule_row.get("pair_order")
    if pair_order not in {"active-first", "off-first"}:
        raise ValueError("scheduled capture lacks a recognized pair_order")
    if "pair_order" in decoded:
        raise ValueError("decoder unexpectedly supplied pair_order metadata")
    return {**decoded, "pair_order": pair_order}


def analyze(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path, restoration_checkpoint: Path,
            independent_verification: Path, output: Path) -> dict[str, Any]:
    plan = read_json(preregistration)
    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or not schedule:
        raise ValueError("frozen plan lacks its scheduled capture rows")
    original_decode = frozen_analyzer.decode_rawburst019
    calls = 0

    def decode_with_pair_order(payload: bytes, *, expected_sample_count: int) -> dict[str, Any]:
        nonlocal calls
        if calls >= len(schedule):
            raise ValueError("frozen analyzer requested more decodes than scheduled captures")
        result = original_decode(payload, expected_sample_count=expected_sample_count)
        decoded = add_pair_order(result, schedule[calls])
        calls += 1
        return decoded

    try:
        # Preserve the preregistered metric code; add only the schedule label it omitted.
        frozen_analyzer.decode_rawburst019 = decode_with_pair_order
        report = frozen_analyzer.analyze(
            preregistration, installation_checkpoint, run_order_path,
            restoration_checkpoint, independent_verification, output)
    finally:
        frozen_analyzer.decode_rawburst019 = original_decode
    if calls != len(schedule):
        raise ValueError(f"frozen analyzer decoded {calls} of {len(schedule)} scheduled captures")

    analyzer_path = Path(frozen_analyzer.__file__).resolve()
    wrapper_path = Path(__file__).resolve()
    report["supplemental_analyzer_compatibility"] = {
        "result": "PASS",
        "correction": "Propagated each frozen schedule pair_order label through the independent decoder return to the analyzer's capture summary. No sample statistic, pair membership, threshold, or disposition was changed.",
        "capture_count": calls,
        "frozen_analyzer_original_failure": {
            "type": "KeyError",
            "message": "'pair_order'",
            "field": "pair summary metadata",
        },
        "frozen_analyzer_source_sha256_lf_normalized": plan[
            "implementation_file_sha256"]["tools/analyze_rawburst019_bootmode.py"],
        "supplemental_wrapper_source": {
            "path": wrapper_path.relative_to(ROOT).as_posix(),
            "sha256_lf_normalized": _canonical_source_sha256(wrapper_path),
        },
        "decoder_module_source_sha256": report["decoder"]["module_source_sha256"],
        "preregistered_pair_orders": [row["pair_order"] for row in schedule],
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
            mode: row["constant_lower20_records_by_source_mode"]
            for mode, row in report["constant_record_by_connection_mode"].items()},
        "supplemental_analyzer_compatibility": "PASS",
        "output": args.output.resolve().as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
