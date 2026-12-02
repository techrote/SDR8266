#!/usr/bin/env python3
"""Describe signed-9-range boundary codes under the upstream S10 decode.

This read-only replay is DESCRIPTIVE-ONLY. It does not modify the pilot's
fixed score or scientific disposition and does not measure RF level or prove
analog/ADC clipping.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PLAN_SCHEMA = "sdr8266-raw32-longcode-pilot-preregistration/1"
RUN_SCHEMA = "sdr8266-raw32-longcode-pilot-run/1"
ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-pilot-campaign-analysis/1"
REPORT_SCHEMA = "sdr8266-raw32-longcode-endpoint-occupancy/2"
CODE_BITS = "1000110111010100001001011001111"
RECEIVERS = ("A", "C")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
CAPTURE_COUNT = 24
ROWS = 32
SCORED_ROWS = 31
SAMPLES_PER_ROW = 64
WORD_BYTES = 4
PAYLOAD_BYTES = ROWS * SAMPLES_PER_ROW * WORD_BYTES
METADATA_BYTES = ROWS * 20
SIGNED9_RANGE_BOUNDARIES = frozenset((-256, 255))


class EndpointOccupancyError(ValueError):
    """Raised when frozen inputs, hashes, or payload layout are inconsistent."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise EndpointOccupancyError(message)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EndpointOccupancyError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _bad_constant(value: str) -> None:
    raise EndpointOccupancyError(f"invalid JSON numeric constant: {value}")


def _json_bytes(data: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                           parse_constant=_bad_constant)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise EndpointOccupancyError(f"cannot parse {label}: {exc}") from exc
    _need(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def _json_file(path: Path, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise EndpointOccupancyError(f"cannot read {label}: {exc}") from exc
    return _json_bytes(data, label), data


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha_file(path: Path) -> str:
    return _sha(path.read_bytes())


def _direct_file(run_dir: Path, value: Any, label: str) -> Path:
    _need(isinstance(value, str) and value != "", f"{label} filename is missing")
    candidate = Path(value)
    _need(not candidate.is_absolute() and len(candidate.parts) == 1 and
          candidate.name == value and value not in {".", ".."},
          f"{label} must be a direct filename under the run directory")
    path = (run_dir / candidate).resolve()
    try:
        path.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise EndpointOccupancyError(f"{label} escapes the run directory") from exc
    return path


def _manifest_artifact(record: dict[str, Any], artifact_key: str,
                       file_field: str, path: Path, *, exact_bytes: int | None = None
                       ) -> dict[str, Any]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise EndpointOccupancyError(f"cannot read {artifact_key}: {exc}") from exc
    artifacts = record.get("artifacts")
    _need(isinstance(artifacts, dict), "run row has no artifact manifest")
    manifest = artifacts.get(artifact_key)
    _need(isinstance(manifest, dict), f"run artifact {artifact_key} is missing")
    digest = _sha(data)
    _need(record.get(file_field) == path.name and
          manifest.get("file") == path.name and
          manifest.get("bytes") == len(data) and
          manifest.get("sha256") == digest,
          f"run artifact manifest for {artifact_key} differs from file bytes")
    if exact_bytes is not None:
        _need(len(data) == exact_bytes,
              f"{artifact_key} must be exactly {exact_bytes} bytes")
    return {"file": path.name, "bytes": len(data), "sha256": digest,
            "_data": data}


def _signed10(lane: int) -> int:
    lane &= 0x3FF
    return lane - 0x400 if lane & 0x200 else lane


def decode_endpoint_occupancy(payload: bytes, code_bits: str = CODE_BITS,
                              row_count: int = ROWS,
                              samples_per_row: int = SAMPLES_PER_ROW
                              ) -> dict[str, Any]:
    """Decode signed-10 lanes and count signed-9-range boundaries by chip group.

    Only rows named by ``code_bits`` are scored. Any remaining payload rows,
    including the registered guard row in the physical run, are excluded.
    Endpoint fractions use RAW32 words/samples as the denominator; an I/Q
    sample contributes once to the union count if either lane is a boundary code.
    """
    _need(isinstance(payload, bytes), "payload must be bytes")
    _need(isinstance(code_bits, str) and len(code_bits) > 0 and
          set(code_bits) <= {"0", "1"}, "code_bits must be a non-empty binary string")
    _need(isinstance(row_count, int) and not isinstance(row_count, bool) and
          row_count >= len(code_bits), "row_count must cover all scored chip rows")
    _need(isinstance(samples_per_row, int) and not isinstance(samples_per_row, bool) and
          samples_per_row > 0, "samples_per_row must be a positive integer")
    expected_bytes = row_count * samples_per_row * WORD_BYTES
    _need(len(payload) == expected_bytes,
          f"payload must be exactly {expected_bytes} bytes")

    by_bit: dict[str, dict[str, Any]] = {
        bit: {"chip_count": 0, "row_indices": [], "sample_denominator": 0,
              "i_endpoint_sample_count": 0, "q_endpoint_sample_count": 0,
              "either_lane_endpoint_sample_count": 0}
        for bit in ("0", "1")
    }
    raw = {"rows_scored": len(code_bits),
           "samples_per_row": samples_per_row,
           "sample_denominator": len(code_bits) * samples_per_row,
           "i_endpoint_sample_count": 0,
           "q_endpoint_sample_count": 0,
           "either_lane_endpoint_sample_count": 0}

    for row, bit in enumerate(code_bits):
        counts = by_bit[bit]
        counts["chip_count"] += 1
        counts["row_indices"].append(row)
        for sample in range(samples_per_row):
            word_offset = (row * samples_per_row + sample) * WORD_BYTES
            word = struct.unpack_from("<I", payload, word_offset)[0]
            i_value = _signed10(word)
            q_value = _signed10(word >> 10)
            i_endpoint = i_value in SIGNED9_RANGE_BOUNDARIES
            q_endpoint = q_value in SIGNED9_RANGE_BOUNDARIES
            either_endpoint = i_endpoint or q_endpoint
            counts["sample_denominator"] += 1
            counts["i_endpoint_sample_count"] += int(i_endpoint)
            counts["q_endpoint_sample_count"] += int(q_endpoint)
            counts["either_lane_endpoint_sample_count"] += int(either_endpoint)
            raw["i_endpoint_sample_count"] += int(i_endpoint)
            raw["q_endpoint_sample_count"] += int(q_endpoint)
            raw["either_lane_endpoint_sample_count"] += int(either_endpoint)

    for counts in by_bit.values():
        denominator = counts["sample_denominator"]
        counts["either_lane_endpoint_fraction"] = (
            None if denominator == 0 else
            counts["either_lane_endpoint_sample_count"] / denominator)
    denominator = raw["sample_denominator"]
    raw["either_lane_endpoint_fraction"] = (
        None if denominator == 0 else
        raw["either_lane_endpoint_sample_count"] / denominator)
    return {"rows_total": row_count,
            "rows_scored": len(code_bits),
            "samples_per_row": samples_per_row,
            "sample_denominator": denominator,
            "raw_endpoint_counts": raw,
            "by_code_bit": by_bit}


def _validate_inputs(plan: dict[str, Any], run: dict[str, Any],
                     analysis: dict[str, Any], plan_sha: str,
                     run_sha: str) -> list[dict[str, Any]]:
    _need(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "input is not the frozen BANK32 long-code preregistration")
    _need(run.get("schema") == RUN_SCHEMA and run.get("result") == "PASS" and
          run.get("preregistration_sha256") == plan_sha,
          "run receipt does not bind a completed run to the exact frozen plan")
    _need(analysis.get("schema") == ANALYSIS_SCHEMA and
          analysis.get("preregistration_sha256") == plan_sha and
          analysis.get("run_sha256") == run_sha,
          "production analysis does not bind the exact plan and run bytes")

    source = plan.get("source_profile")
    _need(isinstance(source, dict) and source.get("code_bits") == CODE_BITS and
          source.get("symbols") == SCORED_ROWS,
          "frozen source profile differs from the fixed 31-chip code")
    profile = plan.get("receiver_profile")
    _need(isinstance(profile, dict) and profile.get("rows") == ROWS and
          profile.get("samples_per_row") == SAMPLES_PER_ROW and
          profile.get("row_31_role") == "guard only; excluded from score",
          "frozen receiver profile differs from the BANK32 scored/guard layout")

    schedule = plan.get("schedule")
    _need(isinstance(schedule, list) and len(schedule) == CAPTURE_COUNT,
          f"frozen schedule must contain {CAPTURE_COUNT} captures")
    _need(run.get("schedule") == schedule,
          "run schedule differs from the frozen preregistration")
    records = run.get("banks")
    production_rows = analysis.get("per_capture")
    _need(isinstance(records, list) and len(records) == CAPTURE_COUNT,
          f"run must contain exactly {CAPTURE_COUNT} capture records")
    _need(isinstance(production_rows, list) and len(production_rows) == CAPTURE_COUNT,
          f"production analysis must contain exactly {CAPTURE_COUNT} capture rows")

    seen: set[str] = set()
    receiver_condition_counts = {
        (receiver, condition): 0
        for receiver in RECEIVERS for condition in CONDITIONS
    }
    for index, (expected, record, production) in enumerate(
            zip(schedule, records, production_rows), start=1):
        _need(isinstance(expected, dict) and isinstance(record, dict) and
              isinstance(production, dict), f"capture {index} schedule rows must be objects")
        capture_id = expected.get("capture_id")
        _need(isinstance(capture_id, str) and capture_id not in seen,
              f"capture {index} ID is missing or duplicated")
        seen.add(capture_id)
        _need(expected.get("sequence") == index and
              expected.get("capture_id") == f"LC{index:02d}" and
              expected.get("block") in (1, 2, 3, 4) and
              expected.get("receiver_alias") in RECEIVERS and
              expected.get("condition") in CONDITIONS and
              expected.get("row_mapping") ==
              "row 0..30 to code chip 0..30; row 31 guard",
              f"capture {capture_id} has an unexpected sequence, receiver, or condition")
        for key in ("sequence", "block", "receiver_alias", "condition", "capture_id"):
            _need(record.get(key) == expected.get(key),
                  f"run capture {capture_id} {key} differs from frozen schedule")
            _need(production.get(key) == expected.get(key),
                  f"analysis capture {capture_id} {key} differs from frozen schedule")
        receiver_condition_counts[(expected["receiver_alias"], expected["condition"])] += 1
    _need(all(value == 4 for value in receiver_condition_counts.values()),
          "schedule must contain four captures for every receiver/condition cell")
    return schedule


def analyze_campaign(plan_path: Path, run_path: Path,
                     analysis_path: Path) -> dict[str, Any]:
    """Validate and analyze the named frozen campaign without modifying inputs."""
    plan_path = plan_path.resolve()
    run_path = run_path.resolve()
    analysis_path = analysis_path.resolve()
    plan, plan_bytes = _json_file(plan_path, "preregistration")
    run, run_bytes = _json_file(run_path, "run receipt")
    analysis, analysis_bytes = _json_file(analysis_path, "production analysis")
    plan_sha = _sha(plan_bytes)
    run_sha = _sha(run_bytes)
    analysis_sha = _sha(analysis_bytes)
    schedule = _validate_inputs(plan, run, analysis, plan_sha, run_sha)

    run_dir = run_path.parent.resolve()
    records = run["banks"]
    production_rows = analysis["per_capture"]
    per_capture: list[dict[str, Any]] = []
    artifact_bindings: list[dict[str, Any]] = []
    for expected, record, production in zip(schedule, records, production_rows):
        capture_id = expected["capture_id"]
        payload_path = _direct_file(run_dir, record.get("payload_file"), "payload")
        metadata_path = _direct_file(run_dir, record.get("metadata_file"), "metadata")
        bank_receipt_path = _direct_file(run_dir, record.get("bank_receipt_file"),
                                         "bank receipt")
        source_state_path = _direct_file(run_dir, record.get("source_state_file"),
                                         "source-state receipt")
        payload_artifact = _manifest_artifact(record, "payload", "payload_file",
                                               payload_path, exact_bytes=PAYLOAD_BYTES)
        metadata_artifact = _manifest_artifact(record, "metadata", "metadata_file",
                                                metadata_path, exact_bytes=METADATA_BYTES)
        receipt_artifact = _manifest_artifact(record, "bank_receipt", "bank_receipt_file",
                                               bank_receipt_path)
        source_artifact = _manifest_artifact(record, "source_state", "source_state_file",
                                              source_state_path)
        artifact_set = {
            "payload": {key: payload_artifact[key] for key in ("file", "bytes", "sha256")},
            "metadata": {key: metadata_artifact[key] for key in ("file", "bytes", "sha256")},
            "bank_receipt": {key: receipt_artifact[key] for key in ("file", "bytes", "sha256")},
            "source_state": {key: source_artifact[key] for key in ("file", "bytes", "sha256")},
        }
        for field, artifact_key in (("payload_sha256", "payload"),
                                    ("metadata_sha256", "metadata"),
                                    ("bank_receipt_sha256", "bank_receipt"),
                                    ("source_state_sha256", "source_state")):
            _need(production.get(field) == artifact_set[artifact_key]["sha256"],
                  f"analysis capture {capture_id} {field} differs from archived bytes")

        replay = decode_endpoint_occupancy(payload_artifact["_data"])
        row: dict[str, Any] = {
            "disposition": "DESCRIPTIVE-ONLY",
            "capture_id": capture_id,
            "sequence": expected["sequence"],
            "block": expected["block"],
            "receiver_alias": expected["receiver_alias"],
            "condition": expected["condition"],
            "rows_scored": SCORED_ROWS,
            "samples_per_row": SAMPLES_PER_ROW,
            "raw_endpoint_counts": replay["raw_endpoint_counts"],
            "input_artifacts": artifact_set,
        }
        if expected["condition"] == "bounded-active":
            row["endpoint_counts_by_code_bit"] = replay["by_code_bit"]
        else:
            row["control_scope"] = (
                "pooled across rows 0..30; no code-bit grouping because no pilot was sent")
        per_capture.append(row)
        artifact_bindings.append({
            "capture_id": capture_id,
            "receiver_alias": expected["receiver_alias"],
            "condition": expected["condition"],
            "artifacts": artifact_set,
        })

    summary_by_receiver: dict[str, Any] = {}
    for receiver in RECEIVERS:
        active_rows = [row for row in per_capture
                       if row["receiver_alias"] == receiver and
                       row["condition"] == "bounded-active"]
        control_rows = [row for row in per_capture
                        if row["receiver_alias"] == receiver and
                        row["condition"] != "bounded-active"]
        active_by_bit: dict[str, Any] = {}
        for bit in ("0", "1"):
            endpoint_count = sum(
                row["endpoint_counts_by_code_bit"][bit]
                ["either_lane_endpoint_sample_count"] for row in active_rows)
            denominator = sum(
                row["endpoint_counts_by_code_bit"][bit]["sample_denominator"]
                for row in active_rows)
            active_by_bit[bit] = {
                "either_lane_endpoint_sample_count": endpoint_count,
                "sample_denominator": denominator,
                "either_lane_endpoint_fraction": (
                    None if denominator == 0 else endpoint_count / denominator),
            }
        control_count = sum(
            row["raw_endpoint_counts"]["either_lane_endpoint_sample_count"]
            for row in control_rows)
        control_denominator = sum(
            row["raw_endpoint_counts"]["sample_denominator"]
            for row in control_rows)
        summary_by_receiver[receiver] = {
            "disposition": "DESCRIPTIVE-ONLY",
            "active_capture_count": len(active_rows),
            "active_union_endpoint_sample_count": sum(
                row["raw_endpoint_counts"]["either_lane_endpoint_sample_count"]
                for row in active_rows),
            "active_union_sample_denominator": sum(
                row["raw_endpoint_counts"]["sample_denominator"]
                for row in active_rows),
            "active_by_code_bit": active_by_bit,
            "control_capture_count": len(control_rows),
            "control_union_endpoint_sample_count": control_count,
            "control_sample_denominator": control_denominator,
            "control_union_endpoint_fraction": (
                None if control_denominator == 0 else
                control_count / control_denominator),
            "aggregation_scope": (
                "pooled sample counts across captures for description only; physical "
                "replicate is the capture"),
        }

    return {
        "schema": REPORT_SCHEMA,
        "result": "PASS",
        "disposition": "DESCRIPTIVE-ONLY",
        "claim_class": "DERIVED/REPLAY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": (
            "Describe occupancy of signed-9-range boundary values under the chosen "
            "signed-10 decode in the completed long-code RAW32 captures; preserve "
            "the fixed campaign score and disposition."),
        "result_semantics": (
            "PASS means that frozen input bindings, artifact hashes, payload sizes, and "
            "endpoint-count arithmetic passed. It is not a scientific gate."),
        "measurement": {
            "score_rows": "0..30; fixed source chip mapping; row 31 guard excluded",
            "signed_lane_decode": (
                "upstream-convention signed 10-bit two's-complement I=bits 0..9, "
                "Q=bits 10..19; this is not an Espressif format specification"),
            "code_bits": CODE_BITS,
            "endpoint_values": [-256, 255],
            "endpoint_semantics": (
                "-256 and +255 are signed-9-range boundary values under the chosen "
                "signed-10 decode, not the signed-10 extrema (-512 and +511)"),
            "per_sample_predicate": (
                "I or Q equals -256 or +255 under the chosen signed-10 decode; a sample "
                "contributes once to the union count even if both lanes are boundary values"),
            "active_group_denominator": (
                "64 times the number of fixed code chips with that bit value, per capture"),
            "active_group_fraction": (
                "either_lane_endpoint_sample_count / sample_denominator"),
            "control_denominator": "31 scored rows times 64 samples per row, per capture",
            "guard_row": "raw payload hash-bound; excluded from endpoint counts",
        },
        "inputs": {
            "plan": {"file": plan_path.name, "sha256": plan_sha},
            "run": {"file": run_path.name, "sha256": run_sha},
            "analysis": {"file": analysis_path.name, "sha256": analysis_sha},
            "analyzer_source": {
                "file": Path(__file__).name,
                "sha256": _sha_file(Path(__file__).resolve()),
            },
            "capture_artifacts": artifact_bindings,
        },
        "fixed_campaign_result_preserved": analysis.get("result"),
        "fixed_campaign_context_preserved": {
            "fixed_detector": analysis.get("fixed_detector"),
            "threshold": analysis.get("threshold"),
            "scientific_score_gate": analysis.get("scientific_score_gate"),
            "source_association": analysis.get("source_association"),
            "source_event_eligibility": analysis.get("source_event_eligibility"),
            "acquisition_integrity": analysis.get("acquisition_integrity"),
            "restoration_gate": analysis.get("restoration_gate"),
        },
        "pooled_descriptive_summary_by_receiver": summary_by_receiver,
        "per_capture": per_capture,
        "limits": [
            "DESCRIPTIVE-ONLY; counts do not change the fixed zero-lag score or campaign result.",
            "The observed boundary-code statistic does not distinguish sign extension, a code clamp, or another transformation; its cause is unresolved.",
            "These values are not established analog/ADC clipping or saturation rails, headroom, or RF level; no scale calibration was made.",
            "Source-off and ARM-only rows are not code-bit grouped; their raw endpoint counts use rows 0..30.",
            "The replay binds input bytes but does not independently validate source acknowledgments or restoration.",
            "Samples and chips within one capture are nested observations; the capture remains the physical replicate.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = analyze_campaign(args.plan, args.run, args.analysis)
        output_path = args.output.resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    except (OSError, EndpointOccupancyError, struct.error, ValueError) as exc:
        report = {
            "schema": REPORT_SCHEMA,
            "result": "FAIL",
            "disposition": "DESCRIPTIVE-ONLY",
            "claim_class": "DERIVED/REPLAY",
            "errors": [{"type": type(exc).__name__, "error": str(exc)}],
        }
        print(json.dumps(report, indent=2, sort_keys=True))
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
