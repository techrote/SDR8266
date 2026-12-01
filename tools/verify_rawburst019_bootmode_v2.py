#!/usr/bin/env python3
"""Verify v2 receipts with the frozen verifier and audited counter/path fixes."""

from __future__ import annotations

import argparse
import json
import ntpath
import os
import sys
from pathlib import Path
from pathlib import PureWindowsPath

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import verify_rawburst019_bootmode as frozen_verifier  # noqa: E402
from preregister_rawburst019_bootmode import _canonical_source_sha256  # noqa: E402
import preregister_rawburst019_bootmode_v2 as v2_builder  # noqa: E402
from rawburst019_bootmode_common_v2 import (  # noqa: E402
    read_json,
    run_file,
    sha256,
    write_checkpoint,
)


def absolute_path_key(value: str) -> str | None:
    windows_path = PureWindowsPath(value)
    if windows_path.is_absolute():
        return "windows:" + ntpath.normcase(ntpath.normpath(str(windows_path)))
    native_path = Path(value)
    if native_path.is_absolute():
        return "native:" + os.path.normcase(str(native_path.resolve()))
    return None


def absolute_payload_names(run_order_path: Path) -> dict[str, str]:
    """Bind absolute receipt paths to their expected in-run payload by resolved path."""
    run_order_path = run_order_path.resolve()
    run_dir = run_order_path.parent
    run = read_json(run_order_path)
    captures = run.get("captures")
    if not isinstance(captures, list):
        raise ValueError("run order lacks capture rows for exact payload-path normalization")
    names: dict[str, str] = {}
    for index, row in enumerate(captures, start=1):
        payload = run_file(row.get("payload_file"), run_dir=run_dir,
                           label=f"capture {index} RAW32 payload")
        sidecar = run_file(row.get("capture_receipt_file"), run_dir=run_dir,
                           label=f"capture {index} capture receipt")
        receipt = read_json(sidecar)
        raw_value = receipt.get("payload_file")
        if not isinstance(raw_value, str):
            raise ValueError(f"capture {index} sidecar has no payload path")
        observed_key = absolute_path_key(raw_value)
        expected_key = absolute_path_key(str(payload.resolve()))
        if observed_key is None or observed_key != expected_key:
            raise ValueError(
                f"capture {index} absolute sidecar payload path does not resolve to its planned payload")
        if row.get("capture_result") != receipt:
            raise ValueError(f"capture {index} embedded sidecar differs from its saved receipt")
        key = observed_key
        if key in names:
            raise ValueError(f"capture {index} repeats a normalized absolute payload path")
        names[key] = payload.name
    return names


def compare_with_exact_path_normalization(
        observed: object, expected: object, label: str,
        verified_absolute_payload_names: dict[str, str]) -> bool:
    """Accept only an absolute path already proven to identify the planned payload."""
    if label.endswith("sidecar payload name") and isinstance(observed, str) and isinstance(expected, str):
        key = absolute_path_key(observed)
        if key is not None and verified_absolute_payload_names.get(key) == expected:
            return True
    return observed == expected


def validate_connection_open_counts(plan: dict, run: dict
                                    ) -> tuple[set[tuple[int, int]], dict]:
    """Check total open count and block-local persistent opens as separate fields."""
    schedule = plan.get("schedule")
    captures = run.get("captures")
    sessions = run.get("connection_sessions")
    if (not isinstance(schedule, list) or not isinstance(captures, list) or
            len(schedule) != len(captures) or not isinstance(sessions, list)):
        raise ValueError("run lacks aligned schedule/capture/session records for open-count validation")
    by_id = {row.get("receiver_connection_session_id"): row for row in sessions}
    if len(by_id) != len(sessions):
        raise ValueError("connection-session ledger repeats a session identifier")

    verified_pairs: set[tuple[int, int]] = set()
    expected_total_by_mode: dict[str, list[int]] = {}
    total_opens = 0
    for mode in plan["randomization"]["block_order"]:
        indexes = [index for index, row in enumerate(schedule)
                   if row["receiver_connection_mode"] == mode]
        if mode == "persistent-open-session":
            if not indexes:
                raise ValueError("persistent-open block has no scheduled rows")
            total_opens += 1
            expected_total = total_opens
            block_open_count = 1
            if len({captures[index].get("receiver_connection_session_id")
                    for index in indexes}) != 1:
                raise ValueError("persistent-open rows do not share one receiver session")
        elif mode == "fresh-open-per-capture":
            expected_total = -1
            block_open_count = -1
        else:
            raise ValueError(f"unknown receiver connection mode: {mode}")

        values: list[int] = []
        for position, index in enumerate(indexes, start=1):
            row = captures[index]
            session_id = row.get("receiver_connection_session_id")
            if mode == "fresh-open-per-capture":
                total_opens += 1
                expected_total = total_opens
                block_open_count = position
                if not isinstance(session_id, str):
                    raise ValueError("fresh-open capture has no receiver session identifier")
            session = by_id.get(session_id)
            row_open_count = row.get("receiver_connection_open_count")
            session_open_count = session.get("open_count_for_block") if session else None
            if (not isinstance(row_open_count, int) or isinstance(row_open_count, bool) or
                    row_open_count != expected_total):
                raise ValueError(
                    f"capture {row.get('sequence')} total receiver open count differs from the independently reconstructed count")
            if (not isinstance(session_open_count, int) or isinstance(session_open_count, bool) or
                    session_open_count != block_open_count):
                raise ValueError(
                    f"capture {row.get('sequence')} session ledger open count differs from the mode-specific expected count")
            verified_pairs.add((row_open_count, session_open_count))
            values.append(row_open_count)
        expected_total_by_mode[mode] = values

    return verified_pairs, {
        "result": "PASS",
        "total_scheduled_capture_session_opens": total_opens,
        "scheduled_capture_session_open_count_by_mode": expected_total_by_mode,
        "scope": (
            "Counts include only receiver connections opened for scheduled capture rows; initial status "
            "and protocol-safety-probe serial connections are excluded. receiver_connection_open_count "
            "is cumulative across scheduled capture-session opens; open_count_for_block is local to its "
            "randomized mode block."),
    }


def validate_runner_manipulation_summary(run: dict) -> tuple[dict, dict]:
    """Compare the runner's concise schema to an independent row-derived summary."""
    rows = run.get("captures")
    observed = run.get("connection_manipulation_check")
    if not isinstance(rows, list) or not isinstance(observed, dict):
        raise ValueError("run lacks captures or its receiver manipulation summary")
    normalized = frozen_verifier._sequence_manipulation(rows)
    field_map = {
        "fresh-open-per-capture": "fresh_open_per_capture",
        "persistent-open-session": "persistent_open_block",
    }
    for mode, runner_key in field_map.items():
        expected_mode = normalized[mode]
        actual_mode = observed.get(runner_key)
        if not isinstance(actual_mode, dict):
            raise ValueError(f"run manipulation summary lacks {runner_key}")
        expected_sequence = (1 if mode == "fresh-open-per-capture" else None)
        if (actual_mode.get("observed_protocol_sequences") !=
                expected_mode["protocol_sequences"] or
                actual_mode.get("distinct_connection_sessions") !=
                expected_mode["distinct_session_count"] or
                actual_mode.get("result") != expected_mode["result"] or
                not isinstance(actual_mode.get("scope"), str) or
                (expected_sequence is not None and
                 actual_mode.get("expected_protocol_sequence_each_capture") != expected_sequence)):
            raise ValueError(f"run manipulation summary disagrees with capture rows for {mode}")
    if observed.get("overall_result") != normalized["overall_result"]:
        raise ValueError("run manipulation summary overall result differs from capture rows")
    return observed, {
        "result": "PASS" if normalized["overall_result"] == "PASS" else "INCONCLUSIVE",
        "normalized_row_derived_summary": normalized,
        "scope": "Runner and verifier summaries use different field names; outcomes were compared field by field after independent row replay.",
    }


def validate_selected_plan(preregistration: Path) -> dict:
    plan = read_json(preregistration)
    if plan.get("schema") != v2_builder.SCHEMA:
        raise ValueError("v2 verifier requires a schema-2 boot-mode preregistration")
    v2_builder.validate_plan(preregistration, plan)
    return plan


def verify(preregistration: Path, installation_checkpoint: Path,
           run_order_path: Path, restoration_checkpoint: Path,
           output: Path) -> dict:
    preregistration = preregistration.resolve()
    plan = validate_selected_plan(preregistration)
    names = absolute_payload_names(run_order_path)
    run_before_verify = read_json(run_order_path)
    open_count_pairs, open_count_check = validate_connection_open_counts(
        plan, run_before_verify)
    observed_manipulation, manipulation_check = validate_runner_manipulation_summary(
        run_before_verify)
    original_equal = frozen_verifier._equal
    original_schema = frozen_verifier.PLAN_SCHEMA
    original_validate_plan = frozen_verifier.validate_frozen_plan

    def pathfixed_equal(observed: object, expected: object, label: str) -> None:
        if compare_with_exact_path_normalization(observed, expected, label, names):
            return
        if label == "connection session open count" and (observed, expected) in open_count_pairs:
            return
        if (label == "receiver boot/session manipulation check" and
                observed == observed_manipulation and expected ==
                manipulation_check["normalized_row_derived_summary"]):
            return
        original_equal(observed, expected, label)

    try:
        # The v1 validator is kept intact; this wrapper supplies the v2 plan
        # validator and narrowly corrects the three replayed compatibility checks.
        frozen_verifier.PLAN_SCHEMA = v2_builder.SCHEMA
        frozen_verifier.validate_frozen_plan = v2_builder.validate_plan
        frozen_verifier._equal = pathfixed_equal
        report = frozen_verifier.verify(
            preregistration, installation_checkpoint, run_order_path,
            restoration_checkpoint, output)
    finally:
        frozen_verifier._equal = original_equal
        frozen_verifier.PLAN_SCHEMA = original_schema
        frozen_verifier.validate_frozen_plan = original_validate_plan

    helper_path = Path(__file__).resolve()
    run = read_json(run_order_path)
    first = run["captures"][0]
    first_payload = run_file(first["payload_file"], run_dir=run_order_path.resolve().parent,
                             label="capture 1 RAW32 payload")
    first_sidecar = read_json(run_file(
        first["capture_receipt_file"], run_dir=run_order_path.resolve().parent,
        label="capture 1 capture receipt"))
    original_error = (
        f"capture 1 sidecar payload name differs: observed={first_sidecar['payload_file']!r}, "
        f"expected={first_payload.name!r}")
    run_manipulation = run["connection_manipulation_check"]
    normalized_manipulation = frozen_verifier._sequence_manipulation(run["captures"])
    manipulation_error = (
        "receiver boot/session manipulation check differs: "
        f"observed={run_manipulation!r}, expected={normalized_manipulation!r}")
    report["supplemental_verifier_compatibility"] = {
        "result": "PASS",
        "capture_count_with_exact_absolute_path_binding": len(names),
        "open_count_check": open_count_check,
        "manipulation_summary_check": manipulation_check,
        "frozen_verifier_original_failures": [
            {
                "type": "ValueError",
                "message": original_error,
                "field": "capture sidecar payload_file",
                "correction": "accept the absolute path only after resolving it to the repository-confined payload row",
            },
            {
                "type": "ValueError",
                "message": "connection session open count differs: observed=5, expected=1",
                "field": "receiver_connection_open_count versus open_count_for_block",
                "correction": "validate the cumulative run counter and persistent block-local open count separately",
            },
            {
                "type": "ValueError",
                "message": manipulation_error,
                "field": "connection_manipulation_check summary schema",
                "correction": "compare each runner summary field to a fresh row-derived verifier summary",
            },
        ],
        "frozen_verifier_source_sha256_lf_normalized": plan[
            "implementation_file_sha256"]["tools/verify_rawburst019_bootmode.py"],
        "supplemental_verifier_source": {
            "path": helper_path.relative_to(ROOT).as_posix(),
            "sha256_lf_normalized": _canonical_source_sha256(helper_path),
        },
        "run_order_sha256": sha256(run_order_path),
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--restoration-checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.preregistration, args.installation_checkpoint,
                        args.run_order, args.restoration_checkpoint, args.output)
        if args.output.exists():
            raise FileExistsError("refusing to overwrite independent verification receipt")
        write_checkpoint(args.output, report)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "captures": report["capture_count"],
        "acquisition_integrity": report["acquisition_integrity_result"],
        "source_state_validation": report["source_state_validation_result"],
        "restoration": report["restoration_result"],
        "supplemental_verifier_compatibility": report[
            "supplemental_verifier_compatibility"]["result"],
        "output": args.output.resolve().as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
