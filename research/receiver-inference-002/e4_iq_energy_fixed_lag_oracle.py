"""Independent standard-library oracle for the fixed-lag E4/CF32 replay.

The oracle validates the pinned physical manifest and frozen plan, rechecks
all E4/CF32 streams, recomputes every fixed-offset statistic, then compares
every capture, pair, and descriptive summary with the Node report. It does
not calculate p-values or access hardware.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import statistics
import struct
import sys
from typing import Any

import e4_iq_energy_coupling_oracle as base_oracle


ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT_REL = "research/receiver-inference-002/e4_iq_energy_fixed_lag_oracle.py"
NODE_SCRIPT_REL = "research/receiver-inference-002/e4_iq_energy_fixed_lag_diagnostic.mjs"
METHOD_REL = "research/receiver-inference-002/E4-IQ-FIXED-LAG-DIAGNOSTIC-METHOD.md"
NODE_SCHEMA = "sdr8266-e4-iq-energy-fixed-lag-diagnostic-v1"
ORACLE_SCHEMA = "sdr8266-e4-iq-energy-fixed-lag-python-oracle-v1"
OFFSETS = (0, 1, 2, 3, 4, 16, 64, 256)
E4_COUNT = 1024
IQ_COUNT = 4096
STRIDE = 4
NUMERIC_TOLERANCE = 1e-10


def _fail(message: str) -> None:
    raise ValueError(message)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("duplicate JSON key: " + key)
        result[key] = value
    return result


def _reject_nonfinite_json(value: str) -> None:
    _fail("non-finite JSON number: " + value)


def _read_json(path: pathlib.Path, label: str) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError("cannot read " + label) from exc
    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_json_no_duplicate_keys,
            parse_constant=_reject_nonfinite_json,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(label + " is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        _fail(label + " root must be an object")
    return value, _sha(raw)


def _source_hash(path: pathlib.Path) -> str:
    try:
        return _sha(path.read_bytes())
    except OSError as exc:
        raise ValueError("cannot hash source: " + str(path)) from exc


def paired_sample_count(delta: int, *, iq_count: int = IQ_COUNT,
                        stride: int = STRIDE) -> int:
    """Count n for which 0 <= stride*n+delta < iq_count, with no wrap."""
    if type(delta) is not int or type(iq_count) is not int or type(stride) is not int:
        _fail("offset, sample count, and stride must be integers")
    if delta < 0 or iq_count <= 0 or stride <= 0:
        _fail("offset, sample count, and stride must be positive/in-range")
    if delta >= iq_count:
        return 0
    return (iq_count - 1 - delta) // stride + 1


def _pearson(x: list[float], y: list[float]) -> float:
    if len(x) != len(y) or len(x) < 2:
        _fail("Pearson vectors must have the same length >= 2")
    if any(not math.isfinite(value) for value in x) or any(not math.isfinite(value) for value in y):
        _fail("Pearson vectors contain a non-finite value")
    mean_x = math.fsum(x) / len(x)
    mean_y = math.fsum(y) / len(y)
    ss_x = math.fsum((value - mean_x) ** 2 for value in x)
    ss_y = math.fsum((value - mean_y) ** 2 for value in y)
    cross = math.fsum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
    if ss_x <= 0.0 or ss_y <= 0.0:
        _fail("correlation is undefined for a constant vector")
    result = cross / math.sqrt(ss_x * ss_y)
    if not math.isfinite(result) or abs(result) >= 1.0:
        _fail("correlation is not finite and Fisher-z invertible")
    return result


def _median(values: list[float]) -> float:
    if not values:
        _fail("cannot summarize an empty group")
    return float(statistics.median(values))


def _checked_raw(root: pathlib.Path, reference: dict[str, Any],
                 expected_bytes: int, label: str) -> tuple[bytes, str]:
    relative = reference.get("path")
    expected_hash = reference.get("sha256")
    if not isinstance(relative, str) or not isinstance(expected_hash, str):
        _fail("invalid " + label + " raw reference")
    raw, digest = base_oracle._read_pinned(root, relative, expected_hash, label)
    if len(raw) != expected_bytes:
        _fail(label + " raw byte count mismatch")
    return raw, digest


def _analyze_capture(root: pathlib.Path, planned: dict[str, Any],
                     manifest_row: dict[str, Any]) -> dict[str, Any]:
    """Revalidate one capture through the independent base oracle, then compute all offsets."""
    verified = base_oracle._analyze_row(root, manifest_row)
    capture_id = planned["capture_id"]
    if verified.get("capture_id") != capture_id:
        _fail("base oracle returned a different capture identity")

    # Re-read both binary streams here rather than deriving nonzero offsets
    # from either the Node output or the base oracle's zero-offset result.
    e4_reference = manifest_row["raw"]
    cf32_reference = verified["inputs"]["cf32_raw"]
    e4_raw, e4_hash = _checked_raw(root, e4_reference, E4_COUNT * 4, "E4 raw stream")
    cf32_raw, cf32_hash = _checked_raw(root, cf32_reference, IQ_COUNT * 8, "CF32 raw stream")

    e4_values = [value[0] for value in struct.iter_unpack("<I", e4_raw)]
    cf32_values = list(struct.iter_unpack("<ff", cf32_raw))
    if len(e4_values) != E4_COUNT or len(cf32_values) != IQ_COUNT:
        _fail(capture_id + " decoded sample count mismatch")
    iq_log_power: list[float] = []
    for real, imag in cf32_values:
        if not math.isfinite(real) or not math.isfinite(imag):
            _fail(capture_id + " contains non-finite CF32 samples")
        power = real * real + imag * imag
        if not math.isfinite(power) or power < 0.0:
            _fail(capture_id + " contains invalid CF32 power")
        iq_log_power.append(math.log1p(power))
    e4_log = [math.log1p(value) for value in e4_values]

    offset_rows: list[dict[str, Any]] = []
    for delta in OFFSETS:
        count = paired_sample_count(delta)
        selected_iq = [iq_log_power[STRIDE * n + delta] for n in range(count)]
        r_value = _pearson(e4_log[:count], selected_iq)
        fisher = math.atanh(r_value)
        if not math.isfinite(fisher):
            _fail(capture_id + " has non-finite Fisher-z")
        offset_rows.append({
            "cf32_index_offset": delta,
            "paired_sample_count": count,
            "pearson_r": r_value,
            "fisher_z": fisher,
        })

    return {
        "capture_id": capture_id,
        "pair_id": planned["pair_id"],
        "pair_index_in_block": planned["pair_index_in_block"],
        "profile": planned["profile"],
        "block": planned["block"],
        "sequence": planned["sequence"],
        "role": planned["role"],
        "active_first": planned["active_first"],
        "mapping": "E4[n] ↔ |CF32[4n+δ]|²",
        "offsets": offset_rows,
        "inputs": {
            "e4_raw": {
                "path": e4_reference["path"], "sha256": e4_hash,
                "byte_count": len(e4_raw),
            },
            "cf32_raw": {
                "path": cf32_reference["path"], "sha256": cf32_hash,
                "byte_count": len(cf32_raw),
            },
            "validated_manifest": verified["inputs"]["binding"],
            "capture_sidecar": verified["inputs"]["capture_sidecar"],
            "e4_metadata": verified["inputs"]["e4_metadata"],
            "cf32_metadata": verified["inputs"]["cf32_metadata"],
        },
    }


def _pair_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(record["pair_id"], []).append(record)
    if len(grouped) != 18:
        _fail("expected exactly 18 matched pairs")
    pairs: list[dict[str, Any]] = []
    for pair_id, members in grouped.items():
        if len(members) != 2:
            _fail("pair does not contain exactly two records: " + pair_id)
        active = next((row for row in members if row["role"] == "active"), None)
        off = next((row for row in members if row["role"] == "off"), None)
        if (active is None or off is None or active["profile"] != off["profile"]
                or active["block"] != off["block"]
                or active["active_first"] != off["active_first"]
                or active["pair_index_in_block"] != off["pair_index_in_block"]):
            _fail("invalid active/off matched pair: " + pair_id)
        offsets: list[dict[str, Any]] = []
        for active_row, off_row in zip(active["offsets"], off["offsets"]):
            if (active_row["cf32_index_offset"] != off_row["cf32_index_offset"]
                    or active_row["paired_sample_count"] != off_row["paired_sample_count"]):
                _fail("pair offset/count mismatch: " + pair_id)
            offsets.append({
                "cf32_index_offset": active_row["cf32_index_offset"],
                "paired_sample_count_per_capture": active_row["paired_sample_count"],
                "active_pearson_r": active_row["pearson_r"],
                "off_pearson_r": off_row["pearson_r"],
                "active_minus_off_fisher_z": active_row["fisher_z"] - off_row["fisher_z"],
            })
        pairs.append({
            "pair_id": pair_id,
            "profile": active["profile"],
            "block": active["block"],
            "pair_index_in_block": active["pair_index_in_block"],
            "active_first": active["active_first"],
            "active_capture_id": active["capture_id"],
            "off_capture_id": off["capture_id"],
            "offsets": offsets,
        })
    return sorted(pairs, key=lambda row: (row["profile"], row["block"], row["pair_index_in_block"]))


def _summarize_records(records: list[dict[str, Any]], pairs: list[dict[str, Any]],
                       offset_index: int) -> dict[str, Any]:
    active = [row["offsets"][offset_index]["pearson_r"] for row in records if row["role"] == "active"]
    off = [row["offsets"][offset_index]["pearson_r"] for row in records if row["role"] == "off"]
    differences = [row["offsets"][offset_index]["active_minus_off_fisher_z"] for row in pairs]
    return {
        "capture_count": len(records),
        "active_capture_count": len(active),
        "off_capture_count": len(off),
        "matched_pair_count": len(pairs),
        "active_median_r": _median(active) if active else None,
        "active_minimum_r": min(active) if active else None,
        "active_maximum_r": max(active) if active else None,
        "off_median_r": _median(off) if off else None,
        "off_minimum_r": min(off) if off else None,
        "off_maximum_r": max(off) if off else None,
        "mean_matched_pair_active_minus_off_fisher_z": math.fsum(differences) / len(differences) if differences else None,
        "median_matched_pair_active_minus_off_fisher_z": _median(differences) if differences else None,
    }


def _summaries(records: list[dict[str, Any]], pairs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    overall: list[dict[str, Any]] = []
    grouped: list[dict[str, Any]] = []
    for offset_index, delta in enumerate(OFFSETS):
        overall.append({
            "cf32_index_offset": delta,
            "paired_sample_count_per_capture": paired_sample_count(delta),
            **_summarize_records(records, pairs, offset_index),
        })
        profiles = sorted({row["profile"] for row in records})
        blocks = sorted({row["block"] for row in records})
        if profiles != [0, 1, 2] or blocks != [1, 2, 3, 4, 5, 6]:
            _fail("unexpected profile/block labels")
        by_profile = []
        for profile in profiles:
            subset = [row for row in records if row["profile"] == profile]
            subset_pairs = [pair for pair in pairs if pair["profile"] == profile]
            by_profile.append({"profile": profile, **_summarize_records(subset, subset_pairs, offset_index),
                               "summary_scope": "Descriptive only; no inferential test."})
        by_block = []
        for block in blocks:
            subset = [row for row in records if row["block"] == block]
            subset_pairs = [pair for pair in pairs if pair["block"] == block]
            by_block.append({"block": block, **_summarize_records(subset, subset_pairs, offset_index),
                             "summary_scope": "Descriptive only; no inferential test."})
        by_cell = []
        for profile in profiles:
            for block in blocks:
                subset = [row for row in records if row["profile"] == profile and row["block"] == block]
                subset_pairs = [pair for pair in pairs if pair["profile"] == profile and pair["block"] == block]
                by_cell.append({"profile": profile, "block": block,
                                **_summarize_records(subset, subset_pairs, offset_index),
                                "summary_scope": "Descriptive only; no inferential test."})
        grouped.append({
            "cf32_index_offset": delta,
            "by_profile": by_profile,
            "by_block": by_block,
            "by_profile_and_block": by_cell,
        })
    return overall, grouped


def _number_equal(left: Any, right: Any, label: str) -> None:
    if isinstance(left, bool) or isinstance(right, bool) or not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        _fail("expected numeric values for " + label)
    if not math.isfinite(float(left)) or not math.isfinite(float(right)) or not math.isclose(
            float(left), float(right), rel_tol=0.0, abs_tol=NUMERIC_TOLERANCE):
        _fail(f"numeric parity failed for {label}: Python={left!r}, Node={right!r}")


def _integer_equal(left: Any, right: Any, label: str) -> None:
    if type(left) is not int or type(right) is not int or left != right:
        _fail(f"integer parity failed for {label}")


def _compare_records(python_rows: list[dict[str, Any]], node_rows: Any) -> int:
    if not isinstance(node_rows, list) or len(node_rows) != len(python_rows):
        _fail("Node capture record count mismatch")
    node_by_id = {row.get("capture_id"): row for row in node_rows if isinstance(row, dict)}
    if len(node_by_id) != len(node_rows) or set(node_by_id) != {row["capture_id"] for row in python_rows}:
        _fail("Node capture IDs differ from independently validated manifest")
    numeric_count = 0
    identity_fields = ("capture_id", "pair_id", "pair_index_in_block", "profile", "block", "sequence", "role", "active_first", "mapping")
    for row in python_rows:
        node = node_by_id[row["capture_id"]]
        for key in identity_fields:
            if node.get(key) != row[key]:
                _fail("capture identity parity failed: " + row["capture_id"] + "/" + key)
        if not isinstance(node.get("offsets"), list) or len(node["offsets"]) != len(OFFSETS):
            _fail("Node per-capture offset list mismatch: " + row["capture_id"])
        for index, expected in enumerate(row["offsets"]):
            observed = node["offsets"][index]
            for key in ("cf32_index_offset", "paired_sample_count"):
                _integer_equal(expected[key], observed.get(key), row["capture_id"] + "/" + key)
            for key in ("pearson_r", "fisher_z"):
                _number_equal(expected[key], observed.get(key), row["capture_id"] + f"/delta{OFFSETS[index]}/{key}")
                numeric_count += 1
        for label in ("e4_raw", "cf32_raw", "validated_manifest", "capture_sidecar", "e4_metadata", "cf32_metadata"):
            if node.get("inputs", {}).get(label) != row["inputs"][label]:
                _fail("capture input identity parity failed: " + row["capture_id"] + "/" + label)
    return numeric_count


def _compare_pairs(python_pairs: list[dict[str, Any]], node_pairs: Any) -> int:
    if not isinstance(node_pairs, list) or len(node_pairs) != len(python_pairs):
        _fail("Node matched-pair count mismatch")
    numeric_count = 0
    identity_fields = ("pair_id", "profile", "block", "pair_index_in_block", "active_first", "active_capture_id", "off_capture_id")
    for expected, observed in zip(python_pairs, node_pairs):
        if not isinstance(observed, dict) or any(observed.get(key) != expected[key] for key in identity_fields):
            _fail("matched-pair identity parity failed")
        if not isinstance(observed.get("offsets"), list) or len(observed["offsets"]) != len(OFFSETS):
            _fail("Node matched-pair offsets mismatch")
        for expected_offset, observed_offset in zip(expected["offsets"], observed["offsets"]):
            for key in ("cf32_index_offset", "paired_sample_count_per_capture"):
                _integer_equal(expected_offset[key], observed_offset.get(key), expected["pair_id"] + "/" + key)
            for key in ("active_pearson_r", "off_pearson_r", "active_minus_off_fisher_z"):
                _number_equal(expected_offset[key], observed_offset.get(key), expected["pair_id"] + f"/delta{expected_offset['cf32_index_offset']}/{key}")
                numeric_count += 1
    return numeric_count


def _compare_summary(expected_rows: list[dict[str, Any]], observed_rows: Any,
                     *, label: str, key_fields: tuple[str, ...]) -> int:
    if not isinstance(observed_rows, list) or len(observed_rows) != len(expected_rows):
        _fail(label + " count mismatch")
    numeric_count = 0
    for expected, observed in zip(expected_rows, observed_rows):
        if not isinstance(observed, dict):
            _fail(label + " row is not an object")
        for key in key_fields:
            if observed.get(key) != expected[key]:
                _fail(label + " identity mismatch: " + key)
        for key, value in expected.items():
            if key in key_fields or key == "summary_scope":
                if key == "summary_scope" and observed.get(key) != value:
                    _fail(label + " summary scope mismatch")
                continue
            if value is None:
                if observed.get(key) is not None:
                    _fail(label + " null parity mismatch: " + key)
            elif type(value) is int:
                _integer_equal(value, observed.get(key), label + "/" + key)
            elif isinstance(value, float):
                _number_equal(value, observed.get(key), label + "/" + key)
                numeric_count += 1
            else:
                if observed.get(key) != value:
                    _fail(label + " value mismatch: " + key)
    return numeric_count


def _compare_grouped(expected_groups: list[dict[str, Any]], observed_groups: Any) -> int:
    if not isinstance(observed_groups, list) or len(observed_groups) != len(expected_groups):
        _fail("profile/block summary offset count mismatch")
    numeric_count = 0
    for expected, observed in zip(expected_groups, observed_groups):
        if observed.get("cf32_index_offset") != expected["cf32_index_offset"]:
            _fail("profile/block summary offset mismatch")
        for group_key, key_fields in (("by_profile", ("profile",)), ("by_block", ("block",)),
                                      ("by_profile_and_block", ("profile", "block"))):
            numeric_count += _compare_summary(
                expected[group_key], observed.get(group_key),
                label=f"profile-block/{expected['cf32_index_offset']}/{group_key}",
                key_fields=key_fields,
            )
    return numeric_count


def _verify_node_sources(root: pathlib.Path, node_report: dict[str, Any]) -> None:
    listed = node_report.get("source_hashes")
    if not isinstance(listed, list):
        _fail("Node source hash list is missing")
    by_path: dict[str, dict[str, Any]] = {}
    for item in listed:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            _fail("invalid Node source-hash entry")
        if item["path"] in by_path:
            _fail("duplicate Node source-hash path")
        by_path[item["path"]] = item
    expected_paths = (
        NODE_SCRIPT_REL,
        METHOD_REL,
        "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs",
        "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py",
    )
    for relative in expected_paths:
        actual = _source_hash(root / pathlib.PurePosixPath(relative))
        if by_path.get(relative, {}).get("sha256") != actual:
            _fail("Node receipt source hash differs from current file: " + relative)


def compute_and_compare(root: pathlib.Path, node_report: dict[str, Any],
                        node_report_sha256: str) -> dict[str, Any]:
    if (node_report.get("schema") != NODE_SCHEMA
            or node_report.get("status") != "PASS"
            or node_report.get("claim_class") != "RETROSPECTIVE_DESCRIPTIVE_ONLY"
            or node_report.get("hardware_accessed") is not False
            or node_report.get("radio_emission") is not False
            or node_report.get("physical_operations") != "NOT_RUN_IN_THIS_ANALYSIS"):
        _fail("Node report schema, status, or scope mismatch")
    method = node_report.get("method")
    if (not isinstance(method, dict) or method.get("fixed_cf32_index_offsets") != list(OFFSETS)
            or method.get("sample_counts", {}).get("e4_per_capture") != E4_COUNT
            or method.get("sample_counts", {}).get("cf32_per_capture") != IQ_COUNT
            or method.get("sample_counts", {}).get("base_stride") != STRIDE):
        _fail("Node fixed-offset method identity mismatch")

    _verify_node_sources(root, node_report)
    plan, manifest, plan_sha, manifest_sha, manifest_by_id = base_oracle._validate_plan_and_manifest(root)
    schedule_sha = plan["schedule_sha256"]
    geometry = manifest.get("session", {}).get("geometry", {})
    replay_geometry = {
        "antenna_center_spacing_cm": geometry.get("antenna_center_spacing_cm"),
        "pcb_edge_gap_cm": geometry.get("pcb_edge_gap_cm"),
    }
    node_inputs = node_report.get("inputs", {})
    expected_refs = {
        "final_manifest": {"path": base_oracle.MANIFEST_REL, "sha256": manifest_sha},
        "plan": {"path": base_oracle.PLAN_REL, "sha256": plan_sha},
    }
    for key, expected in expected_refs.items():
        if node_inputs.get(key) != expected:
            _fail("Node input identity mismatch: " + key)
    if (node_inputs.get("schedule_sha256") != schedule_sha
            or node_inputs.get("capture_count") != base_oracle.EXPECTED_RECORDS
            or node_inputs.get("matched_pair_count") != base_oracle.EXPECTED_PAIRS
            or node_inputs.get("geometry") != replay_geometry):
        _fail("Node schedule/count/geometry identity mismatch")

    planned_by_id = {row["capture_id"]: row for row in plan["schedule"]}
    if set(planned_by_id) != set(manifest_by_id):
        _fail("pinned plan and manifest capture identities differ")
    records = [
        _analyze_capture(root, planned_by_id[capture_id], manifest_by_id[capture_id])
        for capture_id in planned_by_id
    ]
    pairs = _pair_records(records)
    overall, grouped = _summaries(records, pairs)
    numeric_count = _compare_records(records, node_report.get("records"))
    numeric_count += _compare_pairs(pairs, node_report.get("pairs"))
    numeric_count += _compare_summary(
        overall, node_report.get("summary_by_fixed_offset"),
        label="summary_by_fixed_offset", key_fields=("cf32_index_offset", "paired_sample_count_per_capture"),
    )
    numeric_count += _compare_grouped(grouped, node_report.get("profile_block_summaries"))

    return {
        "schema": ORACLE_SCHEMA,
        "status": "PASS",
        "claim_class": "RETROSPECTIVE_DESCRIPTIVE_ONLY",
        "hardware_accessed": False,
        "radio_emission": False,
        "inference": "No p-values, assignment tests, confidence intervals, or lag selection are computed.",
        "inputs": {
            "node_report_sha256": node_report_sha256,
            "final_manifest": {"path": base_oracle.MANIFEST_REL, "sha256": manifest_sha},
            "plan": {"path": base_oracle.PLAN_REL, "sha256": plan_sha},
            "schedule_sha256": schedule_sha,
            "capture_count": len(records),
            "matched_pair_count": len(pairs),
            "geometry": replay_geometry,
            "full_manifest_geometry": geometry,
            "raw_stream_rechecks": "All 36 E4 and 36 CF32 files independently re-read and SHA-256 checked after base metadata/binding validation.",
        },
        "comparison": {
            "node_schema": NODE_SCHEMA,
            "numeric_absolute_tolerance": NUMERIC_TOLERANCE,
            "numeric_fields_compared": numeric_count,
            "identities_counts_and_raw_hashes": "PASS exact",
            "records_pairs_overall_and_profile_block_summaries": "PASS",
        },
        "source_hashes": [
            {"path": SCRIPT_REL, "sha256": _source_hash(root / pathlib.PurePosixPath(SCRIPT_REL))},
            {"path": NODE_SCRIPT_REL, "sha256": _source_hash(root / pathlib.PurePosixPath(NODE_SCRIPT_REL))},
            {"path": METHOD_REL, "sha256": _source_hash(root / pathlib.PurePosixPath(METHOD_REL))},
            {"path": "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs",
             "sha256": _source_hash(root / "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs")},
            {"path": "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py",
             "sha256": _source_hash(root / "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py")},
        ],
        "records": records,
        "pairs": pairs,
        "summary_by_fixed_offset": overall,
        "profile_block_summaries": grouped,
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-report", required=True, help="hash-bound Node JSON report, repository-relative")
    parser.add_argument("--output", help="new JSON output path beneath the repository; defaults to stdout")
    args = parser.parse_args(argv)
    try:
        root = ROOT.resolve(strict=True)
        node_path = base_oracle._safe_file(root, args.node_report)
        node_report, node_digest = _read_json(node_path, "Node fixed-lag report")
        result = compute_and_compare(root, node_report, node_digest)
        rendered = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
        if args.output is None:
            sys.stdout.write(rendered)
            return 0
        output_arg = pathlib.PurePosixPath(args.output.replace("\\", "/"))
        if output_arg.is_absolute() or ".." in output_arg.parts:
            _fail("output path must be repository-relative and cannot contain '..'")
        destination = root.joinpath(*output_arg.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        parent_real = destination.parent.resolve(strict=True)
        try:
            parent_real.relative_to(root)
        except ValueError as exc:
            raise ValueError("output parent resolves outside the repository") from exc
        final_path = parent_real / destination.name
        with final_path.open("xb") as stream:
            stream.write(rendered.encode("utf-8"))
        sys.stdout.write(json.dumps({
            "status": "PASS",
            "output": final_path.relative_to(root).as_posix(),
            "sha256": _sha(rendered.encode("utf-8")),
            "numeric_fields_compared": result["comparison"]["numeric_fields_compared"],
        }, sort_keys=True) + "\n")
        return 0
    except (ValueError, OSError) as exc:
        sys.stderr.write(f"fixed-lag Python oracle failed: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(_main())
