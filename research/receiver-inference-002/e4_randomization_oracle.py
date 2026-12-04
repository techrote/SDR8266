#!/usr/bin/env python3
"""Independent standard-library oracle for the retrospective E4 label audit."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any


LAB_ROOT = Path(__file__).resolve().parents[2]
BASE_RECEIPT = Path("research/receiver-inference-002/e4-repeat-shape-receipt.json")
ARCHIVE_PATH = Path("research/receiver-inference-002/archive.json")
INPUTS_PATH = Path("evidence/derived/sdr-renaissance-001/dsp-inputs.json")
PREREG_PATH = Path("evidence/physical/link/ask-profile-matrix-preregistration-20261129T2210Z.json")
EXPECTED_ARCHIVE_SHA256 = "cb67f9a2b9359741f4b96e444f620e729443bbc264f4f95dcd6ed9c173f27464"
EXPECTED_INPUTS_SHA256 = "9e5fb26852bf0c69894a33800a045dd8b8b1138e6de9b4be06a1a9cd7d7a1889"
EXPECTED_PREREG_SHA256 = "94b1b70278f1ca011f18c7480e67a87e5e1e8d5771bd46f54e09b5ab470f3663"
EXPECTED_BASE_RECEIPT_SCHEMA = "sdr8266-e4-repeat-shape-replay-v1"
EXPECTED_AUDIT_SCHEMA = "sdr8266-e4-profile-label-randomization-audit-v1"
EXPECTED_ORDER = [[1, 2, 0], [0, 2, 1], [2, 1, 0]]
BLOCKS = (1, 2, 3)
PROFILES = (0, 1, 2)
SCORE_TOLERANCE = 1e-10
RANK_TOLERANCE = 1e-12


class VerificationError(RuntimeError):
    """Raised when a source identity or independent replay differs."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.decode("utf-8").replace("\r\n", "\n").encode("utf-8"))


def _load_json(path: Path) -> tuple[bytes, Any]:
    data = path.read_bytes()
    try:
        return data, json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"invalid JSON at {path}: {error}") from error


def _load_base_oracle() -> Any:
    module_path = LAB_ROOT / "tests/e4_repeat_shape_oracle.py"
    spec = importlib.util.spec_from_file_location("sdr8266_e4_repeat_shape_oracle", module_path)
    if spec is None or spec.loader is None:
        raise VerificationError(f"cannot load independent base oracle: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _mean(values: list[float]) -> float:
    if not values or any(not math.isfinite(value) for value in values):
        raise VerificationError("cannot average empty or non-finite values")
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    if not ordered:
        raise VerificationError("cannot take a median of no values")
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _pearson(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or len(left) != 24:
        raise VerificationError("invalid 24-value Pearson input")
    left_mean = _mean(left)
    right_mean = _mean(right)
    left_energy = right_energy = cross_energy = 0.0
    for left_value, right_value in zip(left, right):
        a = left_value - left_mean
        b = right_value - right_mean
        left_energy += a * a
        right_energy += b * b
        cross_energy += a * b
    denominator = math.sqrt(left_energy * right_energy)
    if denominator == 0.0:
        raise VerificationError("degenerate Pearson template correlation")
    return max(-1.0, min(1.0, cross_energy / denominator))


def _analyze_allocation(cells: dict[tuple[int, int], dict[str, Any]],
                        labels_by_block_slot: list[list[int]]) -> dict[str, Any]:
    templates_by_holdout: dict[int, dict[int, list[float]]] = {}
    for held_out_block in BLOCKS:
        templates: dict[int, list[float]] = {}
        for label in PROFILES:
            training: list[list[float]] = []
            for block in BLOCKS:
                if block == held_out_block:
                    continue
                for slot in range(3):
                    if labels_by_block_slot[block - 1][slot] == label:
                        pair = cells.get((block, slot))
                        if pair is None or "active" not in pair or "off" not in pair:
                            raise VerificationError(f"incomplete training cell block={block}, slot={slot}")
                        training.append(pair["active"]["tail"])
            if len(training) != 2:
                raise VerificationError(f"expected two training tails for held-out label {label}")
            templates[label] = [(a + b) / 2.0 for a, b in zip(training[0], training[1])]
        templates_by_holdout[held_out_block] = templates

    folds: list[dict[str, Any]] = []
    for block in BLOCKS:
        for slot in range(3):
            pair = cells.get((block, slot))
            if pair is None or "active" not in pair or "off" not in pair:
                raise VerificationError(f"incomplete held-out cell block={block}, slot={slot}")
            assigned_label = labels_by_block_slot[block - 1][slot]
            templates = templates_by_holdout[block]

            def record_scores(record: dict[str, Any]) -> dict[str, Any]:
                correlations = [
                    {"label": label, "correlation": _pearson(record["tail"], templates[label])}
                    for label in PROFILES
                ]
                own = next(row["correlation"] for row in correlations if row["label"] == assigned_label)
                wrong = max(row["correlation"] for row in correlations if row["label"] != assigned_label)
                return {
                    "correlations_by_label": correlations,
                    "own_label_correlation": own,
                    "best_wrong_label_correlation": wrong,
                    "profile_margin": own - wrong,
                }

            folds.append({
                "held_out_block": block,
                "acquisition_slot": slot,
                "observed_frame_profile": pair["profile"],
                "assigned_profile_label": assigned_label,
                "active": record_scores(pair["active"]),
                "matched_off": record_scores(pair["off"]),
            })

    active_margins = [row["active"]["profile_margin"] for row in folds]
    off_margins = [row["matched_off"]["profile_margin"] for row in folds]
    return {
        "statistic": _mean(active_margins) - _mean(off_margins),
        "active_margin_mean": _mean(active_margins),
        "active_margin_median": _median(active_margins),
        "active_positive_margins": sum(value > 0.0 for value in active_margins),
        "off_margin_mean": _mean(off_margins),
        "off_margin_median": _median(off_margins),
        "off_positive_margins": sum(value > 0.0 for value in off_margins),
        "fold_results": folds,
    }


def _assert_close(actual: Any, expected: Any, label: str,
                  tolerance: float = SCORE_TOLERANCE) -> float:
    if (not isinstance(actual, (int, float)) or isinstance(actual, bool)
            or not math.isfinite(float(actual))
            or not isinstance(expected, (int, float)) or isinstance(expected, bool)
            or not math.isfinite(float(expected))):
        raise VerificationError(f"{label}: non-finite or non-numeric score")
    difference = abs(float(actual) - float(expected))
    if difference > tolerance:
        raise VerificationError(f"{label}: difference {difference:.12g} exceeds {tolerance:.12g}")
    return difference


def _assert_result_close(actual: dict[str, Any], expected: dict[str, Any], label: str) -> float:
    largest = 0.0
    for field in ("statistic", "active_margin_mean", "active_margin_median", "off_margin_mean", "off_margin_median"):
        largest = max(largest, _assert_close(actual.get(field), expected.get(field), f"{label}.{field}"))
    for field in ("active_positive_margins", "off_positive_margins"):
        if actual.get(field) != expected.get(field):
            raise VerificationError(f"{label}.{field} differs")
    actual_folds = actual.get("fold_results")
    expected_folds = expected.get("fold_results")
    if not isinstance(actual_folds, list) or not isinstance(expected_folds, list) or len(actual_folds) != 9 or len(expected_folds) != 9:
        raise VerificationError(f"{label} must contain nine fold records")
    for actual_fold, expected_fold in zip(actual_folds, expected_folds):
        for field in ("held_out_block", "acquisition_slot", "observed_frame_profile", "assigned_profile_label"):
            if actual_fold.get(field) != expected_fold.get(field):
                raise VerificationError(f"{label} fold identity {field} differs")
        for role in ("active", "matched_off"):
            actual_role = actual_fold.get(role, {})
            expected_role = expected_fold.get(role, {})
            actual_correlations = actual_role.get("correlations_by_label")
            expected_correlations = expected_role.get("correlations_by_label")
            if not isinstance(actual_correlations, list) or not isinstance(expected_correlations, list) or len(actual_correlations) != 3 or len(expected_correlations) != 3:
                raise VerificationError(f"{label} fold {role} must contain all three templates")
            for actual_score, expected_score in zip(actual_correlations, expected_correlations):
                if actual_score.get("label") != expected_score.get("label"):
                    raise VerificationError(f"{label} fold {role} template label differs")
                largest = max(largest, _assert_close(actual_score.get("correlation"), expected_score.get("correlation"), f"{label} fold {role} template"))
            for field in ("own_label_correlation", "best_wrong_label_correlation", "profile_margin"):
                largest = max(largest, _assert_close(actual_role.get(field), expected_role.get(field), f"{label} fold {role}.{field}"))
    return largest


def verify(synthesis_root: Path, receipt_path: Path) -> dict[str, Any]:
    synthesis_root = synthesis_root.resolve()
    receipt_path = receipt_path if receipt_path.is_absolute() else LAB_ROOT / receipt_path
    receipt_path = receipt_path.resolve()
    _, receipt = _load_json(receipt_path)
    if receipt.get("schema") != EXPECTED_AUDIT_SCHEMA or receipt.get("claim_class") != "RETROSPECTIVE_EXPLORATORY":
        raise VerificationError("unexpected randomization audit schema or claim class")

    archive_bytes, archive = _load_json(LAB_ROOT / ARCHIVE_PATH)
    input_bytes, input_manifest = _load_json(LAB_ROOT / INPUTS_PATH)
    prereg_bytes, prereg = _load_json(LAB_ROOT / PREREG_PATH)
    for actual, expected, label in (
        (_canonical_text_sha256(archive_bytes), EXPECTED_ARCHIVE_SHA256, "archive manifest"),
        (_canonical_text_sha256(input_bytes), EXPECTED_INPUTS_SHA256, "DSP input manifest"),
        (_canonical_text_sha256(prereg_bytes), EXPECTED_PREREG_SHA256, "preregistration"),
    ):
        if actual != expected:
            raise VerificationError(f"{label} hash differs from pinned method")
    if prereg.get("schedule", {}).get("random_seed") != 82661129 or prereg.get("schedule", {}).get("block_profile_order") != EXPECTED_ORDER:
        raise VerificationError("preregistered block profile order differs")

    receipt_inputs = receipt.get("inputs", {})
    for field, expected_hash in (
        ("archive_manifest", EXPECTED_ARCHIVE_SHA256),
        ("dsp_input_manifest", EXPECTED_INPUTS_SHA256),
        ("preregistration", EXPECTED_PREREG_SHA256),
    ):
        if receipt_inputs.get(field, {}).get("sha256", "").lower() != expected_hash:
            raise VerificationError(f"receipt does not bind the pinned {field}")
    if (receipt_inputs.get("observed_labels_by_block_slot") != EXPECTED_ORDER
            or receipt_inputs.get("allocation_space") != "all 6^3 = 216 within-block profile-label permutations; each active/off pair remains together"):
        raise VerificationError("receipt allocation-space identity differs from the fixed method")
    if (receipt.get("physical_operations") != "NOT_RUN" or receipt.get("hardware_accessed") is not False
            or receipt.get("radio_emission") is not False):
        raise VerificationError("offline audit receipt must record no physical or radio operations")

    source_rows = {row.get("path"): row.get("sha256", "") for row in receipt.get("source_files", [])}
    if len(source_rows) != len(receipt.get("source_files", [])):
        raise VerificationError("source identity list contains duplicate paths")
    for relative, expected_hash in source_rows.items():
        if not isinstance(relative, str) or relative.startswith("/") or ".." in Path(relative).parts:
            raise VerificationError(f"unsafe source identity path: {relative!r}")
        path = LAB_ROOT / relative
        if not expected_hash or _canonical_text_sha256(path.read_bytes()).lower() != expected_hash.lower():
            raise VerificationError(f"source identity missing or changed: {relative}")

    base_receipt_path = LAB_ROOT / BASE_RECEIPT
    base_bytes, base_receipt = _load_json(base_receipt_path)
    if _canonical_text_sha256(base_bytes).lower() != receipt.get("inputs", {}).get("base_repeat_shape_receipt_sha256", "").lower():
        raise VerificationError("base repeat-shape receipt hash differs from the audit input binding")
    if receipt.get("prior_repeat_shape_validation", {}).get("result") != "PASS":
        raise VerificationError("receipt does not record the passing source-pinned base validation")
    base_oracle = _load_base_oracle()
    base_verification = base_oracle.verify(synthesis_root, LAB_ROOT, BASE_RECEIPT)
    if base_receipt.get("schema") != EXPECTED_BASE_RECEIPT_SCHEMA or base_verification.get("records") != 18:
        raise VerificationError("independent source-pinned base verification did not pass")

    archive_by_path = {
        row["path"]: row
        for row in archive.get("records", [])
        if row.get("format") == "e4u32" and row.get("group") == "randomized_matrix"
    }
    inputs = [row for row in input_manifest.get("receivers", []) if row.get("label") == "randomized_matrix"]
    if len(archive_by_path) != 18 or len(inputs) != 18:
        raise VerificationError("expected 18 unique source-pinned randomized-matrix records")

    cells: dict[tuple[int, int], dict[str, Any]] = {}
    for input_row in inputs:
        archived = archive_by_path.get(input_row.get("path"))
        if archived is None:
            raise VerificationError(f"archive record missing: {input_row.get('path')}")
        block, profile = base_oracle._block_profile(input_row["path"])
        if input_row.get("profile") != profile:
            raise VerificationError("capture filename/profile identity differs")
        role = "off" if input_row.get("role") == "baseline" else input_row.get("role")
        order = EXPECTED_ORDER[block - 1]
        slot = order.index(profile)
        raw = base_oracle._safe_read(synthesis_root, archived["path"], archived["sha256"])
        samples = base_oracle._decode_e4(raw, archived["count"], archived["path"])
        _, tail = base_oracle._fit_header_and_tail(samples, float(input_row["sample_rate"]))
        cell = cells.setdefault((block, slot), {"profile": profile})
        if cell["profile"] != profile or role in cell:
            raise VerificationError(f"duplicate or mismatched matched cell block={block}, slot={slot}")
        cell[role] = {"profile": profile, "tail": tail, "path": archived["path"], "sha256": archived["sha256"].lower()}
    if len(cells) != 9 or any("active" not in cell or "off" not in cell for cell in cells.values()):
        raise VerificationError("incomplete matched active/off cell matrix")

    expected_cells = receipt.get("matrix_cells")
    actual_cells = [
        {
            "block": block,
            "acquisition_slot": slot,
            "observed_profile": cells[(block, slot)]["profile"],
            "active_path": cells[(block, slot)]["active"]["path"],
            "active_sha256": cells[(block, slot)]["active"]["sha256"],
            "matched_off_path": cells[(block, slot)]["off"]["path"],
            "matched_off_sha256": cells[(block, slot)]["off"]["sha256"],
        }
        for block in BLOCKS for slot in range(3)
    ]
    if expected_cells != actual_cells:
        raise VerificationError("source-recomputed matrix cell identities differ from receipt")

    allocations = list(itertools.product(itertools.permutations(PROFILES), repeat=3))
    if len(allocations) != 216 or len(set(allocations)) != 216:
        raise VerificationError("independent allocation enumeration did not produce 216 unique assignments")
    expected_distribution = receipt.get("exact_distribution", {})
    distribution_rows = expected_distribution.get("rows")
    if not isinstance(distribution_rows, list) or len(distribution_rows) != 216:
        raise VerificationError("audit receipt must contain all 216 allocation rows")
    actual_rows: list[dict[str, Any]] = []
    for labels in allocations:
        labels_by_block_slot = [list(row) for row in labels]
        result = _analyze_allocation(cells, labels_by_block_slot)
        actual_rows.append({
            "labels_by_block_slot": labels_by_block_slot,
            "statistic": result["statistic"],
            "active_margin_mean": result["active_margin_mean"],
            "off_margin_mean": result["off_margin_mean"],
            "active_positive_margins": result["active_positive_margins"],
            "off_positive_margins": result["off_positive_margins"],
        })
    largest_distribution_difference = 0.0
    for index, (actual, expected) in enumerate(zip(actual_rows, distribution_rows)):
        if actual["labels_by_block_slot"] != expected.get("labels_by_block_slot"):
            raise VerificationError(f"allocation row {index} assignment order differs")
        for field in ("active_positive_margins", "off_positive_margins"):
            if actual[field] != expected.get(field):
                raise VerificationError(f"allocation row {index} {field} differs")
        for field in ("statistic", "active_margin_mean", "off_margin_mean"):
            largest_distribution_difference = max(largest_distribution_difference, _assert_close(
                actual[field], expected.get(field), f"allocation row {index} {field}"))

    observed_allocation = [list(row) for row in EXPECTED_ORDER]
    observed_key = tuple(tuple(row) for row in observed_allocation)
    if observed_key not in allocations:
        raise VerificationError("observed preregistered allocation is absent from the distribution")
    observed_result = _analyze_allocation(cells, observed_allocation)
    largest_observed_difference = _assert_result_close(
        observed_result, receipt.get("observed_allocation_result", {}), "observed allocation")

    observed_statistic = observed_result["statistic"]
    lower = sum(row["statistic"] < observed_statistic - RANK_TOLERANCE for row in actual_rows)
    ties = sum(abs(row["statistic"] - observed_statistic) <= RANK_TOLERANCE for row in actual_rows)
    greater = sum(row["statistic"] > observed_statistic + RANK_TOLERANCE for row in actual_rows)
    rank_values = {
        "assignments": len(actual_rows),
        "statistic_min": min(row["statistic"] for row in actual_rows),
        "statistic_max": max(row["statistic"] for row in actual_rows),
        "observed_rank_min": lower + 1,
        "observed_rank_max": lower + ties,
        "observed_tie_count": ties,
        "strictly_lower_count": lower,
        "strictly_greater_count": greater,
        "rank_tolerance": RANK_TOLERANCE,
    }
    for field in ("assignments", "observed_rank_min", "observed_rank_max", "observed_tie_count", "strictly_lower_count", "strictly_greater_count"):
        if rank_values[field] != expected_distribution.get(field):
            raise VerificationError(f"exact distribution {field} differs")
    for field in ("statistic_min", "statistic_max", "rank_tolerance"):
        _assert_close(rank_values[field], expected_distribution.get(field), f"exact distribution {field}")

    off_control = receipt.get("off_control", {})
    if (off_control.get("records") != 9 or off_control.get("positive_profile_margins") != observed_result["off_positive_margins"]
            or off_control.get("result") != "DESCRIPTIVE"):
        raise VerificationError("matched-off summary accounting differs")
    _assert_close(off_control.get("mean_profile_margin"), observed_result["off_margin_mean"], "off-control mean margin")
    _assert_close(off_control.get("median_profile_margin"), observed_result["off_margin_median"], "off-control median margin")
    off_rows = off_control.get("observed_off_margins_by_fold", [])
    if len(off_rows) != 9:
        raise VerificationError("off-control summary must list all nine matched controls")
    for actual_fold, off_row in zip(observed_result["fold_results"], off_rows):
        if (actual_fold["held_out_block"] != off_row.get("block")
                or actual_fold["acquisition_slot"] != off_row.get("acquisition_slot")
                or actual_fold["assigned_profile_label"] != off_row.get("assigned_profile_label")):
            raise VerificationError("matched-off fold identity differs")
        _assert_close(actual_fold["matched_off"]["profile_margin"], off_row.get("profile_margin"), "off-control fold margin")

    return {
        "result": "PASS",
        "independent_base_replay": "PASS",
        "source_verified_records": 18,
        "independent_allocations": len(actual_rows),
        "observed_statistic": observed_statistic,
        "observed_rank_min": rank_values["observed_rank_min"],
        "observed_rank_max": rank_values["observed_rank_max"],
        "observed_tie_count": ties,
        "largest_distribution_difference": largest_distribution_difference,
        "largest_observed_fold_difference": largest_observed_difference,
        "claim_limit": "retrospective exploratory allocation rank; not a p-value or prospective confirmation",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthesis_root", type=Path, help="checkout containing the pinned E4 captures and sidecars")
    parser.add_argument("receipt", type=Path, help="randomization audit JSON, absolute or relative to the lab root")
    args = parser.parse_args()
    try:
        result = verify(args.synthesis_root, args.receipt)
    except (OSError, KeyError, TypeError, ValueError, VerificationError, ZeroDivisionError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
