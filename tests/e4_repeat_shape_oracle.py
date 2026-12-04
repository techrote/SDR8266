#!/usr/bin/env python3
"""Independent standard-library oracle for the frozen E4 repeat-shape receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any


EXPECTED_REVISION = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
EXPECTED_GROUP = "randomized_matrix"
EXPECTED_GAIN_PROFILE = "sp8esa-rf0-vga0"
PROFILE_FRAMES = {
    0: "55d301a5f5",
    1: "55d3023c0c",
    2: "55d3039646",
}
BLOCKS = (1, 2, 3)
PROFILES = (0, 1, 2)
HEADER_BITS = tuple((byte >> shift) & 1 for byte in (0x55, 0xD3) for shift in range(7, -1, -1))
APERTURE = 0.6
CLOCK_RANGE = 0.03
CLOCK_STEPS = 61
SYMBOL_SECONDS = 0.03
FIT_FLOAT_TOLERANCE = 1e-7
SCORE_FLOAT_TOLERANCE = 1e-10


class VerificationError(RuntimeError):
    """Raised when an input identity or replay result differs from the receipt."""


def _read_json(path: Path) -> tuple[bytes, Any]:
    data = path.read_bytes()
    try:
        return data, json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"invalid JSON: {path}: {error}") from error


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.decode("utf-8").replace("\r\n", "\n").encode("utf-8"))


def _safe_read(root: Path, relative_path: str, expected_hash: str) -> bytes:
    normalized = relative_path.replace("\\", "/")
    parts = normalized.split("/")
    if not normalized or normalized.startswith("/") or any(part in ("", "..") for part in parts):
        raise VerificationError(f"unsafe source path: {relative_path}")
    root_path = root.resolve()
    candidate = root_path.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as error:
        raise VerificationError(f"source path escapes donor root: {relative_path}") from error
    data = candidate.read_bytes()
    actual_hash = _sha256(data)
    if actual_hash.lower() != expected_hash.lower():
        raise VerificationError(f"SHA-256 mismatch for {relative_path}: {actual_hash}")
    return data


def _sum(values: Any) -> float:
    """Accumulate left to right to mirror the independently checked JS arithmetic."""
    total = 0.0
    for value in values:
        total += value
    return total


def _mean(values: list[float]) -> float:
    if not values:
        raise VerificationError("cannot take the mean of an empty sequence")
    return _sum(values) / len(values)


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    left_mean = _mean(left)
    right_mean = _mean(right)
    left_energy = 0.0
    right_energy = 0.0
    cross_energy = 0.0
    for left_value, right_value in zip(left, right):
        a = left_value - left_mean
        b = right_value - right_mean
        left_energy += a * a
        right_energy += b * b
        cross_energy += a * b
    denominator = math.sqrt(left_energy * right_energy)
    if denominator == 0.0:
        return None
    return max(-1.0, min(1.0, cross_energy / denominator))


def _decode_e4(data: bytes, expected_count: int, relative_path: str) -> list[float]:
    if not isinstance(expected_count, int) or expected_count < 1 or len(data) != expected_count * 4:
        raise VerificationError(f"byte/count mismatch for {relative_path}: {len(data)} bytes, {expected_count} samples")
    return [sample[0] for sample in struct.iter_unpack("<I", data)]


def _fit_header_and_tail(samples: list[float], sample_rate_hz: float) -> tuple[dict[str, Any], list[float]]:
    if len(samples) < 64 or not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise VerificationError("invalid finite capture or reported cadence")

    prefix = [0.0]
    for value in samples:
        prefix.append(prefix[-1] + value)

    def integral(position: float) -> float:
        index = math.floor(position)
        return prefix[index] + (position - index) * samples[index] if index < len(samples) else prefix[index]

    def aperture_value(start: int, period: float, symbol: int) -> float:
        low = start + (symbol + (1.0 - APERTURE) / 2.0) * period
        high = low + APERTURE * period
        return (integral(high) - integral(low)) / (high - low)

    nominal_period = sample_rate_hz * SYMBOL_SECONDS
    selected: dict[str, float] | None = None
    candidates = 0
    for grid_index in range(CLOCK_STEPS):
        factor = 1.0 - CLOCK_RANGE + 2.0 * CLOCK_RANGE * grid_index / (CLOCK_STEPS - 1)
        period = nominal_period * factor
        last_start = math.floor(len(samples) - 40 * period)
        for start in range(last_start + 1):
            header_levels = [aperture_value(start, period, symbol) for symbol in range(16)]
            score = _pearson(header_levels, list(HEADER_BITS))
            candidates += 1
            if score is None:
                continue
            if (selected is None
                    or score > selected["score"] + 1e-12
                    or (abs(score - selected["score"]) <= 1e-12
                        and abs(factor - 1.0) < abs(selected["factor"] - 1.0))):
                selected = {"start": start, "period": period, "factor": factor, "score": score}

    if selected is None:
        raise VerificationError("no non-degenerate header candidate in the frozen search")

    levels = [aperture_value(int(selected["start"]), selected["period"], symbol) for symbol in range(40)]
    mark_values = [value for value, bit in zip(levels[:16], HEADER_BITS) if bit]
    space_values = [value for value, bit in zip(levels[:16], HEADER_BITS) if not bit]
    mark = _mean(mark_values)
    space = _mean(space_values)
    threshold = (mark + space) / 2.0
    header_errors = sum(int(value > threshold) != bit for value, bit in zip(levels[:16], HEADER_BITS))
    mark_minus_space = mark - space
    if mark_minus_space == 0.0 or not math.isfinite(mark_minus_space):
        raise VerificationError("zero or non-finite fitted header contrast")
    accepted = selected["score"] >= 0.65 and header_errors <= 1 and mark > space
    normalized_tail = [(value - threshold) / mark_minus_space for value in levels[16:]]
    if len(normalized_tail) != 24 or any(not math.isfinite(value) for value in normalized_tail):
        raise VerificationError("header-normalized tail is invalid")

    fit = {
        "candidates": candidates,
        "start_sample": int(selected["start"]),
        "period_samples": selected["period"],
        "clock_factor": selected["factor"],
        "score": selected["score"],
        "header_errors": header_errors,
        "accepted": accepted,
        "threshold": threshold,
        "mark_minus_space": mark_minus_space,
    }
    return fit, normalized_tail


def _block_profile(relative_path: str) -> tuple[int, int]:
    match = re.search(r"block0([1-3])-frame([0-2])-[^/\\]+\.e4u32$", relative_path, re.IGNORECASE)
    if match is None:
        raise VerificationError(f"randomized-matrix path lacks a valid block/profile: {relative_path}")
    return int(match.group(1)), int(match.group(2))


def _check_close(actual: Any, expected: Any, tolerance: float, label: str) -> float:
    if not isinstance(actual, (int, float)) or isinstance(actual, bool) or not math.isfinite(actual):
        raise VerificationError(f"{label}: actual value is not finite numeric")
    if not isinstance(expected, (int, float)) or isinstance(expected, bool) or not math.isfinite(expected):
        raise VerificationError(f"{label}: expected value is not finite numeric")
    difference = abs(float(actual) - float(expected))
    if difference > tolerance:
        raise VerificationError(f"{label}: difference {difference:.12g} exceeds tolerance {tolerance:.12g}")
    return difference


def _check_fit(actual: dict[str, Any], expected: dict[str, Any], path: str) -> float:
    largest = 0.0
    for field in ("candidates", "start_sample", "header_errors"):
        if actual[field] != expected.get(field):
            raise VerificationError(f"header fit mismatch for {path} {field}: {actual[field]!r} != {expected.get(field)!r}")
    if actual["accepted"] is not expected.get("accepted"):
        raise VerificationError(f"header fit mismatch for {path} accepted")
    for field in ("period_samples", "clock_factor", "score", "threshold", "mark_minus_space"):
        largest = max(largest, _check_close(actual[field], expected.get(field), FIT_FLOAT_TOLERANCE, f"{path} header_fit.{field}"))
    return largest


def _profile_median(values: list[float]) -> float:
    if not values:
        raise VerificationError("cannot summarize an empty set of folds")
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def verify(synthesis_root: Path, lab_root: Path, receipt_path: Path) -> dict[str, Any]:
    synthesis_root = synthesis_root.resolve()
    lab_root = lab_root.resolve()
    if not receipt_path.is_absolute():
        receipt_path = lab_root / receipt_path
    receipt_path = receipt_path.resolve()

    archive_path = lab_root / "research/receiver-inference-002/archive.json"
    manifest_path = lab_root / "evidence/derived/sdr-renaissance-001/dsp-inputs.json"
    _, archive = _read_json(archive_path)
    archive_bytes = archive_path.read_bytes()
    _, manifest = _read_json(manifest_path)
    manifest_bytes = manifest_path.read_bytes()
    _, receipt = _read_json(receipt_path)

    if manifest.get("source_commit") != EXPECTED_REVISION:
        raise VerificationError(f"DSP input manifest revision is not pinned: {manifest.get('source_commit')}")
    options = manifest.get("receiver_options", {})
    expected_options = {"aperture": APERTURE, "minimumScore": 0.65, "clockRange": CLOCK_RANGE, "clockSteps": CLOCK_STEPS}
    if options != expected_options:
        raise VerificationError(f"preamble receiver options differ from frozen method: {options!r}")
    if receipt.get("schema") != "sdr8266-e4-repeat-shape-replay-v1":
        raise VerificationError("unexpected repeated-shape receipt schema")

    receipt_inputs = receipt.get("inputs", {})
    if receipt_inputs.get("synthesis_revision") != EXPECTED_REVISION:
        raise VerificationError("receipt does not pin the expected synthesis revision")
    expected_archive_hash = receipt_inputs.get("archive_manifest", {}).get("sha256", "")
    expected_manifest_hash = receipt_inputs.get("dsp_input_manifest", {}).get("sha256", "")
    actual_archive_hash = _canonical_text_sha256(archive_bytes)
    actual_manifest_hash = _canonical_text_sha256(manifest_bytes)
    if actual_archive_hash.lower() != expected_archive_hash.lower():
        raise VerificationError("archive manifest hash differs from receipt")
    if actual_manifest_hash.lower() != expected_manifest_hash.lower():
        raise VerificationError("DSP input manifest hash differs from receipt")

    oracle_path = "tests/e4_repeat_shape_oracle.py"
    oracle_identity = next((row for row in receipt.get("source_files", []) if row.get("path") == oracle_path), None)
    if oracle_identity is None:
        raise VerificationError("receipt does not pin the independent Python oracle")
    actual_oracle_hash = _canonical_text_sha256((lab_root / oracle_path).read_bytes())
    if actual_oracle_hash.lower() != oracle_identity.get("sha256", "").lower():
        raise VerificationError("independent Python oracle source hash differs from receipt")

    archive_rows = [row for row in archive.get("records", [])
                    if row.get("format") == "e4u32" and row.get("group") == EXPECTED_GROUP]
    archive_by_path = {row["path"]: row for row in archive_rows}
    input_rows = [row for row in manifest.get("receivers", []) if row.get("label") == EXPECTED_GROUP]
    if len(archive_rows) != 18 or len(archive_by_path) != 18 or len(input_rows) != 18:
        raise VerificationError("expected exactly 18 unique randomized-matrix E4 records")

    expected_receipt_records = {row["path"]: row for row in receipt.get("records", [])}
    if len(expected_receipt_records) != 18:
        raise VerificationError("receipt must contain exactly 18 unique records")

    normalized_rows: list[dict[str, Any]] = []
    receipt_records: list[dict[str, Any]] = []
    cells: dict[tuple[int, int], list[tuple[str, str]]] = {}
    maximum_fit_difference = 0.0
    for input_row in input_rows:
        relative_path = input_row["path"]
        archived = archive_by_path.get(relative_path)
        if archived is None:
            raise VerificationError(f"DSP input is absent from archive: {relative_path}")
        block, path_profile = _block_profile(relative_path)
        profile = input_row.get("profile")
        role = "off" if input_row.get("role") == "baseline" else input_row.get("role")
        if profile not in PROFILES or path_profile != profile or block not in BLOCKS:
            raise VerificationError(f"invalid profile/block identity: {relative_path}")
        expected_frame = PROFILE_FRAMES[profile]
        if input_row.get("expected", "").lower() != expected_frame:
            raise VerificationError(f"profile/frame mapping mismatch: {relative_path}")
        if (archived.get("revision") != EXPECTED_REVISION or archived.get("root") != "synthesis"
                or archived.get("group") != EXPECTED_GROUP or archived.get("role") != role
                or archived.get("count") != input_row.get("sample_count")
                or archived.get("sha256", "").lower() != input_row.get("sha256", "").lower()
                or not math.isclose(archived.get("reportedSampleRate", float("nan")), input_row.get("sample_rate", float("nan")), rel_tol=1e-9, abs_tol=1e-9)
                or f"block0{block}-frame{profile}-" not in archived.get("pair", "")):
            raise VerificationError(f"archive/DSP input identity mismatch: {relative_path}")

        raw = _safe_read(synthesis_root, archived["path"], archived["sha256"])
        samples = _decode_e4(raw, archived["count"], relative_path)
        sidecar_bytes = _safe_read(synthesis_root, input_row["capture"], input_row["capture_receipt_sha256"])
        try:
            sidecar = json.loads(sidecar_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise VerificationError(f"invalid capture sidecar {input_row['capture']}: {error}") from error
        e4 = sidecar.get("e4_series", {})
        if (e4.get("raw_sha256", "").lower() != input_row["sha256"].lower()
                or e4.get("sample_count") != input_row["sample_count"]
                or e4.get("sample_stride") != 4
                or not math.isclose(e4.get("sample_rate_hz_derived", float("nan")), input_row["sample_rate"], rel_tol=1e-9, abs_tol=1e-9)):
            raise VerificationError(f"capture sidecar/E4 identity mismatch: {input_row['capture']}")
        preparation = sidecar.get("receiver_preparation", {})
        if (sidecar.get("receiver_prepared_before_capture") is not True
                or sidecar.get("receiver_gain_profile_requested") != EXPECTED_GAIN_PROFILE
                or preparation.get("gain_profile") != EXPECTED_GAIN_PROFILE
                or preparation.get("readback_verified") is not True
                or preparation.get("rf_gain_code") != 0
                or preparation.get("vga_gain_code") != 0):
            raise VerificationError(f"receiver preparation mismatch: {input_row['capture']}")
        if role == "active":
            control = sidecar.get("transmission_control", {})
            config = control.get("configuration", {})
            final_info = control.get("final_info", {})
            if (config.get("frame_profile_id") != profile
                    or config.get("frame_hex", "").lower() != expected_frame
                    or control.get("frame_complete_verified") is not True
                    or control.get("start_verified") is not True
                    or control.get("stop_verified") is not True
                    or final_info.get("radio") != "off"
                    or final_info.get("shutdown_checks_passed") is not True):
                raise VerificationError(f"active source/final-state metadata mismatch: {input_row['capture']}")
        elif (sidecar.get("transmitter_state_verified_off") is not True
              or sidecar.get("firmware", {}).get("radio") != "off"):
            raise VerificationError(f"source-off control is unverified: {input_row['capture']}")

        fit, tail = _fit_header_and_tail(samples, float(input_row["sample_rate"]))
        expected_record = expected_receipt_records.get(relative_path)
        if expected_record is None:
            raise VerificationError(f"record missing from receipt: {relative_path}")
        if (expected_record.get("sha256", "").lower() != archived["sha256"].lower()
                or expected_record.get("sample_count") != archived["count"]
                or expected_record.get("capture_sidecar_sha256", "").lower() != input_row["capture_receipt_sha256"].lower()):
            raise VerificationError(f"receipt input identity mismatch: {relative_path}")
        maximum_fit_difference = max(maximum_fit_difference, _check_fit(fit, expected_record.get("header_fit", {}), relative_path))
        normalized_rows.append({"block": block, "profile": profile, "role": role, "tail": tail})
        receipt_records.append(expected_record)
        cell = (block, profile)
        cells.setdefault(cell, []).append((role, archived["pair"]))

    if set(expected_receipt_records) != {row["path"] for row in receipt_records}:
        raise VerificationError("receipt record set does not exactly match the pinned input matrix")
    if len(cells) != 9:
        raise VerificationError(f"expected all nine block/profile cells, got {len(cells)}")
    for cell, members in cells.items():
        if (len(members) != 2 or sorted(role for role, _ in members) != ["active", "off"]
                or members[0][1] != members[1][1]):
            raise VerificationError(f"invalid matched active/off cell: {cell}")

    folds: list[dict[str, Any]] = []
    by_key = {(row["block"], row["profile"], row["role"]): row for row in normalized_rows}
    for block in BLOCKS:
        templates: dict[int, list[float]] = {}
        for profile in PROFILES:
            training = [by_key[(other_block, profile, "active")]["tail"]
                        for other_block in BLOCKS if other_block != block]
            templates[profile] = [(a + b) / 2.0 for a, b in zip(training[0], training[1])]
        for profile in PROFILES:
            held_out = by_key[(block, profile, "active")]["tail"]
            matched_off = by_key[(block, profile, "off")]["tail"]
            wrong = [{"profile": other, "correlation": _pearson(held_out, templates[other])}
                     for other in PROFILES if other != profile]
            own_score = _pearson(held_out, templates[profile])
            off_score = _pearson(matched_off, templates[profile])
            wrong_scores = [row["correlation"] for row in wrong]
            if own_score is None or off_score is None or any(value is None for value in wrong_scores):
                raise VerificationError(f"degenerate Pearson score in fold block={block}, profile={profile}")
            wrong_max = max(wrong_scores)
            folds.append({
                "held_out_block": block,
                "held_out_profile": profile,
                "training_blocks": [other for other in BLOCKS if other != block],
                "active_own_profile_correlation": own_score,
                "matched_off_own_profile_correlation": off_score,
                "wrong_profile_correlations": wrong,
                "wrong_profile_max_correlation": wrong_max,
                "active_minus_matched_off": own_score - off_score,
                "active_minus_wrong_profile_max": own_score - wrong_max,
            })

    expected_analysis = receipt.get("analysis", {})
    expected_folds = expected_analysis.get("fold_results", [])
    if expected_analysis.get("folds") != 9 or len(expected_folds) != 9:
        raise VerificationError("receipt must report nine held-out folds")
    if expected_analysis.get("input_records") != 18 or expected_analysis.get("active_records") != 9 or expected_analysis.get("matched_off_records") != 9:
        raise VerificationError("receipt input accounting differs from the 18-record matrix")

    maximum_score_difference = 0.0
    score_fields = (
        "active_own_profile_correlation",
        "matched_off_own_profile_correlation",
        "wrong_profile_max_correlation",
        "active_minus_matched_off",
        "active_minus_wrong_profile_max",
    )
    for actual, expected in zip(folds, expected_folds):
        if (actual["held_out_block"] != expected.get("held_out_block")
                or actual["held_out_profile"] != expected.get("held_out_profile")
                or actual["training_blocks"] != expected.get("training_blocks")):
            raise VerificationError("fold identity or training blocks differ from receipt")
        actual_wrong = actual["wrong_profile_correlations"]
        expected_wrong = expected.get("wrong_profile_correlations", [])
        if len(actual_wrong) != 2 or len(expected_wrong) != 2:
            raise VerificationError("each fold must contain two wrong-profile controls")
        for field in score_fields:
            maximum_score_difference = max(maximum_score_difference, _check_close(
                actual[field], expected.get(field), SCORE_FLOAT_TOLERANCE,
                f"fold block={actual['held_out_block']} profile={actual['held_out_profile']} {field}"))
        for actual_control, expected_control in zip(actual_wrong, expected_wrong):
            if actual_control["profile"] != expected_control.get("profile"):
                raise VerificationError("wrong-profile control identity differs from receipt")
            maximum_score_difference = max(maximum_score_difference, _check_close(
                actual_control["correlation"], expected_control.get("correlation"), SCORE_FLOAT_TOLERANCE,
                f"fold wrong-profile correlation block={actual['held_out_block']} profile={actual['held_out_profile']}"))

    expected_profiles = expected_analysis.get("by_profile", [])
    if len(expected_profiles) != 3:
        raise VerificationError("receipt must contain three profile summaries")
    maximum_median_difference = 0.0
    median_fields = {
        "active_own_profile_correlation": "active_own_profile_correlation",
        "matched_off_own_profile_correlation": "matched_off_own_profile_correlation",
        "wrong_profile_max_correlation": "wrong_profile_max_correlation",
        "active_minus_matched_off": "active_minus_matched_off",
        "active_minus_wrong_profile_max": "active_minus_wrong_profile_max",
    }
    for profile in PROFILES:
        actual_folds = [row for row in folds if row["held_out_profile"] == profile]
        expected_profile = next((row for row in expected_profiles if row.get("profile") == profile), None)
        if len(actual_folds) != 3 or expected_profile is None or expected_profile.get("folds") != 3:
            raise VerificationError(f"invalid profile fold coverage: {profile}")
        for field, summary_field in median_fields.items():
            expected_summary = expected_profile.get(summary_field, {})
            if expected_summary.get("valid_folds") != 3:
                raise VerificationError(f"invalid profile summary accounting: profile {profile} {summary_field}")
            actual_median = _profile_median([row[field] for row in actual_folds])
            maximum_median_difference = max(maximum_median_difference, _check_close(
                actual_median, expected_summary.get("median"), SCORE_FLOAT_TOLERANCE,
                f"profile {profile} median {summary_field}"))

    own_gt_off = sum(row["active_minus_matched_off"] > 0.0 for row in folds)
    own_gt_wrong = sum(row["active_minus_wrong_profile_max"] > 0.0 for row in folds)
    return {
        "records": len(normalized_rows),
        "folds": len(folds),
        "profiles": len(PROFILES),
        "max_fit_difference": maximum_fit_difference,
        "max_fold_score_difference": maximum_score_difference,
        "max_profile_median_difference": maximum_median_difference,
        "active_own_gt_matched_off_folds": own_gt_off,
        "active_own_gt_wrong_profile_folds": own_gt_wrong,
        "tolerances": {"fit_fields": FIT_FLOAT_TOLERANCE, "fold_scores_and_medians": SCORE_FLOAT_TOLERANCE},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthesis_root", type=Path, help="checkout of the pinned synthesis data revision")
    parser.add_argument("lab_root", type=Path, help="RECEIVER-INFERENCE-002 laboratory repository root")
    parser.add_argument("receipt", type=Path, help="committed repeated-shape receipt, absolute or relative to LAB_ROOT")
    arguments = parser.parse_args()
    try:
        result = verify(arguments.synthesis_root, arguments.lab_root, arguments.receipt)
    except (OSError, KeyError, TypeError, ValueError, VerificationError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(
        "PASS: independently matched {records} records, {folds} folds, {profiles} profile medians; "
        "max differences fit={max_fit_difference:.3g}, fold={max_fold_score_difference:.3g}, "
        "median={max_profile_median_difference:.3g}; own>off={active_own_gt_matched_off_folds}/9, "
        "own>wrong={active_own_gt_wrong_profile_folds}/9; tolerances fit={fit_fields:.1g}, scores={fold_scores_and_medians:.1g}".format(
            **result, fit_fields=result["tolerances"]["fit_fields"],
            fold_scores_and_medians=result["tolerances"]["fold_scores_and_medians"])
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
