"""Create a hash-bound post-hoc profile/block summary of an E4 holdout."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
from typing import Any


INVOCATION_SCHEMA = "sdr8266-e4-prospective-replay-invocation-v1"
OUTPUT_SCHEMA = "sdr8266-e4-holdout-descriptive-decomposition-v1"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve(root: Path, relative: str) -> Path:
    base = root.resolve()
    candidate = (base / relative).resolve()
    if candidate != base and base not in candidate.parents:
        raise ValueError(f"path escapes repository root: {relative}")
    if not candidate.is_file():
        raise ValueError(f"required file is missing: {relative}")
    return candidate


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _correlation(row: dict[str, Any]) -> float:
    value = row.get("shape_correlation_to_profile_template")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"missing own-template correlation: {row.get('capture_id')}")
    result = float(value)
    if not math.isfinite(result) or not -1.000000000001 <= result <= 1.000000000001:
        raise ValueError(f"invalid own-template correlation: {row.get('capture_id')}")
    return result


def _active_margin(row: dict[str, Any]) -> float:
    own = _correlation(row)
    wrong = row.get("shape_correlation_to_wrong_profile_templates")
    if not isinstance(wrong, dict) or len(wrong) != 2:
        raise ValueError(f"expected two wrong-template correlations: {row.get('capture_id')}")
    values = []
    for value in wrong.values():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"invalid wrong-template correlation: {row.get('capture_id')}")
        numeric = float(value)
        if not math.isfinite(numeric) or not -1.000000000001 <= numeric <= 1.000000000001:
            raise ValueError(f"invalid wrong-template correlation: {row.get('capture_id')}")
        values.append(numeric)
    return own - max(values)


def _validate_rows(rows: Any) -> list[dict[str, Any]]:
    if not isinstance(rows, list) or len(rows) != 36:
        raise ValueError("expected exactly 36 replay records")
    parsed: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("replay record must be a JSON object")
        capture_id = row.get("capture_id")
        if not isinstance(capture_id, str) or not capture_id or capture_id in seen:
            raise ValueError("capture IDs must be nonempty and unique")
        seen.add(capture_id)
        if row.get("role") not in {"active", "off"}:
            raise ValueError(f"invalid source role: {capture_id}")
        profile = row.get("profile")
        block = row.get("block")
        if (isinstance(profile, bool) or not isinstance(profile, int) or profile not in {0, 1, 2}
                or isinstance(block, bool) or not isinstance(block, int) or block not in {1, 2, 3, 4, 5, 6}):
            raise ValueError(f"invalid profile or block: {capture_id}")
        if not isinstance(row.get("pair_id"), str) or not row["pair_id"]:
            raise ValueError(f"missing pair ID: {capture_id}")
        if not isinstance(row.get("exact_expected_frame_and_crc"), bool):
            raise ValueError(f"missing exact-frame result: {capture_id}")
        _correlation(row)
        _active_margin(row)
        parsed.append(row)

    pairs: dict[str, list[dict[str, Any]]] = {}
    for row in parsed:
        pairs.setdefault(row["pair_id"], []).append(row)
    if len(pairs) != 18:
        raise ValueError("expected exactly 18 matched active/off pairs")
    for pair_id, members in pairs.items():
        if len(members) != 2 or {item["role"] for item in members} != {"active", "off"}:
            raise ValueError(f"pair must contain one active and one off row: {pair_id}")
        if len({(item["profile"], item["block"]) for item in members}) != 1:
            raise ValueError(f"pair profile/block differs: {pair_id}")
    for profile in range(3):
        if sum(row["profile"] == profile and row["role"] == "active" for row in parsed) != 6:
            raise ValueError(f"profile {profile} must contain six active rows")
        if sum(row["profile"] == profile and row["role"] == "off" for row in parsed) != 6:
            raise ValueError(f"profile {profile} must contain six off rows")
    for block in range(1, 7):
        if sum(row["block"] == block and row["role"] == "active" for row in parsed) != 3:
            raise ValueError(f"block {block} must contain three active rows")
        if sum(row["block"] == block and row["role"] == "off" for row in parsed) != 3:
            raise ValueError(f"block {block} must contain three off rows")
    cells = [(profile, block) for profile in range(3) for block in range(1, 7)]
    if {(row["profile"], row["block"]) for row in parsed} != set(cells):
        raise ValueError("expected exactly one matched pair for every profile/block cell")
    return parsed


def analyze_report(report: dict[str, Any], invocation: dict[str, Any]) -> dict[str, Any]:
    if invocation.get("schema") != INVOCATION_SCHEMA or invocation.get("result") != "PASS":
        raise ValueError("a passing frozen replay invocation receipt is required")
    if invocation.get("scientific_gate_status") != "PASS":
        raise ValueError("the frozen primary scientific gate must have passed")
    if invocation.get("physical_operations") != "NONE" or invocation.get("serial_accessed") is not False:
        raise ValueError("invocation receipt must prove this was an offline replay")
    if report.get("schema") != "sdr8266-e4-prospective-holdout-replay-v1":
        raise ValueError("unexpected Node replay report schema")
    if (report.get("hardware_accessed_by_replay") is not False
            or report.get("radio_emission_by_replay") is not False):
        raise ValueError("Node report must prove it used no hardware or RF emission")
    if (report.get("integrity_gate") != "PASS"
            or report.get("source_state_gate") != "PASS"
            or not isinstance(report.get("shape_gate"), dict)
            or report["shape_gate"].get("status") != "PASS"):
        raise ValueError("the replay report must pass integrity, source-state and shape gates")
    artifacts = invocation.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("invocation receipt is missing artifact bindings")
    node_report = artifacts.get("node_replay_report")
    plan = artifacts.get("plan")
    templates = artifacts.get("templates")
    if not all(isinstance(item, dict) for item in (node_report, plan, templates)):
        raise ValueError("invocation receipt is missing the report, plan or template binding")
    if (report.get("plan_sha256") != plan.get("sha256")
            or report.get("template_artifact_sha256") != templates.get("sha256")):
        raise ValueError("Node report plan/template hashes differ from invocation bindings")
    rows = _validate_rows(report.get("records"))
    overall_active_margin = mean(_active_margin(row) for row in rows if row["role"] == "active")
    profile_test = invocation.get("profile_specificity_randomization")
    if not isinstance(profile_test, dict):
        raise ValueError("invocation receipt is missing the primary profile statistic")
    reported_active_margin = profile_test.get("statistic_mean_active_profile_margin")
    if isinstance(reported_active_margin, bool) or not isinstance(reported_active_margin, (int, float)):
        raise ValueError("invocation receipt has an invalid primary profile statistic")
    if not math.isclose(overall_active_margin, reported_active_margin, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError("profile-margin reconstruction disagrees with the invocation receipt")

    paired: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for row in rows:
        pair = paired.setdefault(row["pair_id"], ({}, {}))
        paired[row["pair_id"]] = (row, pair[1]) if row["role"] == "active" else (pair[0], row)

    profiles: dict[str, Any] = {}
    for profile in range(3):
        active = [row for row in rows if row["profile"] == profile and row["role"] == "active"]
        off = [row for row in rows if row["profile"] == profile and row["role"] == "off"]
        profile_pairs = [pair for pair in paired.values() if pair[0]["profile"] == profile]
        margins = [_active_margin(row) for row in active]
        profiles[str(profile)] = {
            "active_exact_frame_and_crc": sum(row["exact_expected_frame_and_crc"] for row in active),
            "active_records": len(active),
            "off_exact_frame_and_crc": sum(row["exact_expected_frame_and_crc"] for row in off),
            "off_records": len(off),
            "active_own_template_correlation_mean": mean(_correlation(row) for row in active),
            "active_own_template_correlation_median": median(_correlation(row) for row in active),
            "off_own_template_correlation_mean": mean(_correlation(row) for row in off),
            "paired_active_minus_off_own_template_mean": mean(
                _correlation(active_row) - _correlation(off_row)
                for active_row, off_row in profile_pairs
            ),
            "active_correct_minus_best_wrong_mean": mean(margins),
            "active_correct_minus_best_wrong_median": median(margins),
            "active_correct_minus_best_wrong_negative_pairs": sum(value < 0 for value in margins),
        }

    blocks: dict[str, Any] = {}
    for block in range(1, 7):
        active = [row for row in rows if row["block"] == block and row["role"] == "active"]
        off = [row for row in rows if row["block"] == block and row["role"] == "off"]
        block_pairs = [pair for pair in paired.values() if pair[0]["block"] == block]
        blocks[str(block)] = {
            "active_exact_frame_and_crc": sum(row["exact_expected_frame_and_crc"] for row in active),
            "active_records": len(active),
            "off_exact_frame_and_crc": sum(row["exact_expected_frame_and_crc"] for row in off),
            "off_records": len(off),
            "paired_active_minus_off_own_template_mean": mean(
                _correlation(active_row) - _correlation(off_row)
                for active_row, off_row in block_pairs
            ),
            "active_correct_minus_best_wrong_mean": mean(_active_margin(row) for row in active),
        }

    lobo = {
        str(omitted): mean(
            _active_margin(row)
            for row in rows
            if row["role"] == "active" and row["block"] != omitted
        )
        for omitted in range(1, 7)
    }
    return {
        "schema": OUTPUT_SCHEMA,
        "analysis_class": "POST_HOC_DESCRIPTIVE_ONLY",
        "primary_gate_modified": False,
        "new_p_values_computed": False,
        "claim_scope": "one-session profile/block decomposition of the already-passing frozen E4 replay",
        "source_bindings": {
            "invocation_receipt": invocation.get("_path"),
            "invocation_receipt_sha256": invocation.get("_sha256"),
            "node_replay_report": artifacts["node_replay_report"]["path"],
            "node_replay_report_sha256": artifacts["node_replay_report"]["sha256"],
            "plan_sha256": invocation.get("artifacts", {}).get("plan", {}).get("sha256"),
            "templates_sha256": invocation.get("artifacts", {}).get("templates", {}).get("sha256"),
        },
        "overall": {
            "active_correct_minus_best_wrong_mean": overall_active_margin,
            "active_exact_frame_and_crc": sum(
                row["exact_expected_frame_and_crc"] for row in rows if row["role"] == "active"
            ),
            "active_records": 18,
            "off_exact_frame_and_crc": sum(
                row["exact_expected_frame_and_crc"] for row in rows if row["role"] == "off"
            ),
            "off_records": 18,
        },
        "profiles": profiles,
        "blocks": blocks,
        "leave_one_block_out_active_margin_mean": lobo,
        "interpretation": (
            "Descriptive decomposition selected after the primary result. It does not revise the frozen gate, "
            "add inferential tests, or permit pooling sessions."
        ),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="repository root")
    parser.add_argument("--invocation", required=True, help="frozen replay invocation receipt")
    parser.add_argument("--output", required=True, help="descriptive JSON output path")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    root = Path(args.root).resolve()
    invocation_path = _resolve(root, args.invocation)
    invocation = _read_json(invocation_path)
    artifacts = invocation.get("artifacts")
    if not isinstance(artifacts, dict) or not isinstance(artifacts.get("node_replay_report"), dict):
        raise ValueError("invocation receipt is missing the Node report binding")
    node_ref = artifacts["node_replay_report"]
    node_path = _resolve(root, node_ref.get("path", ""))
    if _sha256(node_path) != node_ref.get("sha256"):
        raise ValueError("Node replay report hash does not match its invocation receipt")
    invocation["_path"] = args.invocation
    invocation["_sha256"] = _sha256(invocation_path)
    result = analyze_report(_read_json(node_path), invocation)
    tool_path = Path(__file__).resolve()
    result["source_bindings"]["analysis_tool"] = tool_path.relative_to(root).as_posix()
    result["source_bindings"]["analysis_tool_sha256"] = _sha256(tool_path)
    output_path = root / args.output
    if output_path.resolve() != root and root not in output_path.resolve().parents:
        raise ValueError("output path escapes repository root")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(result, indent=2, sort_keys=True) + "\n"
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(serialized)
    print(json.dumps({
        "status": "PASS",
        "analysis_class": result["analysis_class"],
        "active_exact_frame_and_crc": result["overall"]["active_exact_frame_and_crc"],
        "off_exact_frame_and_crc": result["overall"]["off_exact_frame_and_crc"],
        "output": args.output,
        "output_sha256": _sha256(output_path),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
