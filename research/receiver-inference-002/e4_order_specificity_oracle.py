#!/usr/bin/env python3
"""Independent standard-library replay of the E4/CF32 order assay.

This reader does not import the Node implementation or existing E4 analysis
code. It independently checks the frozen evidence and recomputes every score.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path, PurePosixPath
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
FREEZE_REL = "research/receiver-inference-002/e4_order_specificity_freeze.json"
METHOD_REL = "research/receiver-inference-002/E4-ORDER-SPECIFICITY-METHOD.md"
SCRIPT_REL = "research/receiver-inference-002/e4_order_specificity.mjs"
ORACLE_REL = "research/receiver-inference-002/e4_order_specificity_oracle.py"
TEST_REL = "tests/test_e4_order_specificity.py"
PROFILE_FRAMES = {"0": "55d301a5f5", "1": "55d3023c0c", "2": "55d3039646"}
TRAIN_INDICES = tuple(range(1, 15))
TAIL_FIRST = 16
TAIL_COUNT = 24
APERTURE = 0.6
RANK_TOLERANCE = 1e-12
EXPECTED_INPUT_PATHS = (
    "research/receiver-inference-002/e4-prospective-holdout-plan.json",
    "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json",
    "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json",
    "research/receiver-inference-002/e4-prospective-templates.json",
    "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-invocation.json",
    "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay.json",
    "research/receiver-inference-002/e4-holdout-symbol-history-freeze.json",
    "research/receiver-inference-002/e4-holdout-symbol-history-result.json",
)
DOMAINS = ("e4", "cf32_log_power_at_e4_stride")
METRICS = ("structure_vs_typical_rotation", "exact_order_advantage_vs_best_rotation")


class VerificationError(RuntimeError):
    """Raised when a pinned input, source, or result is inconsistent."""


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def identity(root: Path, relative: str) -> dict[str, str]:
    return {"path": relative, "sha256": sha256((root / relative).read_bytes())}


def safe_read(root: Path, relative: str, expected_hash: str, label: str) -> bytes:
    normalized = relative.replace("\\", "/") if isinstance(relative, str) else ""
    parts = PurePosixPath(normalized).parts
    if (not normalized or PurePosixPath(normalized).is_absolute()
            or any(part in ("", ".", "..") for part in parts)
            or (parts and ":" in parts[0]) or "\\" in normalized):
        raise VerificationError(f"unsafe evidence path for {label}: {relative}")
    root_real = root.resolve()
    candidate = root_real.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root_real)
    except ValueError as error:
        raise VerificationError(f"evidence path escapes root for {label}: {relative}") from error
    raw = candidate.read_bytes()
    if sha256(raw).lower() != str(expected_hash).lower():
        raise VerificationError(f"SHA-256 mismatch for {label}: {relative}")
    return raw


def read_json_bytes(raw: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise VerificationError(f"invalid JSON {label}: {error}") from error
    if not isinstance(value, dict):
        raise VerificationError(f"{label} must be a JSON object")
    return value


def read_json(root: Path, relative: str, expected_hash: str, label: str) -> dict[str, Any]:
    return read_json_bytes(safe_read(root, relative, expected_hash, label), label)


def mean(values: list[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2.0


def frame_bits(frame_hex: str) -> list[int]:
    if not isinstance(frame_hex, str) or len(frame_hex) != 10:
        raise VerificationError("profile frame must be five bytes of hex")
    try:
        raw = bytes.fromhex(frame_hex)
    except ValueError as error:
        raise VerificationError("profile frame contains invalid hex") from error
    if len(raw) != 5:
        raise VerificationError("profile frame must decode to five bytes")
    return [(byte >> shift) & 1 for byte in raw for shift in range(7, -1, -1)]


def join_relative(parent: str, child: str) -> str:
    if (not isinstance(child, str) or not child or "\\" in child
            or child.startswith("/") or ":" in child.split("/")[0]):
        raise VerificationError("unsafe relative filename in capture sidecar")
    relative = str(PurePosixPath(parent).parent / child)
    normalized = str(PurePosixPath(relative))
    if normalized in (".", "..") or normalized.startswith("../") or normalized.startswith("/"):
        raise VerificationError("sidecar path escapes capture directory")
    return normalized


def decode_u32le(raw: bytes, count: int, label: str) -> list[int]:
    if len(raw) != count * 4:
        raise VerificationError(f"u32 byte/count mismatch: {label}")
    return [entry[0] for entry in struct.iter_unpack("<I", raw)]


def decode_cf32(raw: bytes, count: int, label: str) -> tuple[list[float], list[float]]:
    if len(raw) != count * 8:
        raise VerificationError(f"CF32 byte/count mismatch: {label}")
    real: list[float] = []
    imag: list[float] = []
    for index, (re, im) in enumerate(struct.iter_unpack("<ff", raw)):
        if not math.isfinite(re) or not math.isfinite(im):
            raise VerificationError(f"non-finite CF32 at {label}:{index}")
        real.append(float(re))
        imag.append(float(im))
    return real, imag


def aperture_means(samples: list[float] | list[int], start: int, period: float) -> list[float]:
    if isinstance(start, bool) or not isinstance(start, int) or not math.isfinite(period) or period <= 0:
        raise VerificationError("invalid frozen fit start/period")
    prefix = [0.0]
    for sample in samples:
        prefix.append(prefix[-1] + float(sample))

    def integral(position: float) -> float:
        whole = math.floor(position)
        if whole < 0 or whole > len(samples):
            raise VerificationError("fractional aperture outside sample stream")
        if whole == len(samples):
            return prefix[whole]
        return prefix[whole] + (position - whole) * float(samples[whole])

    result: list[float] = []
    for symbol in range(40):
        low = start + (symbol + (1.0 - APERTURE) / 2.0) * period
        high = low + APERTURE * period
        if low < 0 or high > len(samples):
            raise VerificationError(f"symbol {symbol} aperture outside sample stream")
        result.append((integral(high) - integral(low)) / (high - low))
    return result


def fit_static_header(levels: list[float], bits: list[int]) -> dict[str, float | int]:
    by_bit = [[], []]
    for index in TRAIN_INDICES:
        by_bit[bits[index]].append(levels[index])
    if not by_bit[0] or not by_bit[1]:
        raise VerificationError("header training lacks one bit value")
    intercept = math.fsum(by_bit[0]) / len(by_bit[0])
    mean_one = math.fsum(by_bit[1]) / len(by_bit[1])
    gain = mean_one - intercept
    residuals = [levels[index] - (intercept + gain * bits[index]) for index in TRAIN_INDICES]
    training_sse = math.fsum(value * value for value in residuals)
    if not all(math.isfinite(value) for value in (intercept, gain, training_sse)):
        raise VerificationError("non-finite static header fit")
    return {"intercept": intercept, "gain": gain, "training_sse": training_sse,
            "training_symbols": len(TRAIN_INDICES)}


def rotate(bits: list[int], amount: int) -> list[int]:
    return bits[amount:] + bits[:amount]


def order_scores(levels: list[float], frame: str, domain: str) -> dict[str, Any]:
    bits = frame_bits(frame)
    if len(levels) != 40 or len(bits) != 40:
        raise VerificationError("expected forty symbol levels and bits")
    fit = fit_static_header(levels, bits)
    tail_bits = bits[TAIL_FIRST:]
    tail_levels = levels[TAIL_FIRST:]
    errors: list[float] = []
    for rotation in range(TAIL_COUNT):
        shifted = rotate(tail_bits, rotation)
        residuals = [tail_levels[index] - (fit["intercept"] + fit["gain"] * shifted[index])
                     for index in range(TAIL_COUNT)]
        value = math.fsum(residual * residual for residual in residuals)
        if not math.isfinite(value):
            raise VerificationError(f"non-finite SSE for {domain}, rotation {rotation}")
        errors.append(value)
    zero = errors[0]
    nonzero = errors[1:]
    denominator = TAIL_COUNT * float(fit["gain"]) ** 2
    median_nonzero = median(nonzero)
    minimum_nonzero = min(nonzero)
    structure = ((median_nonzero - zero) / denominator) if denominator > 0 else None
    exact = ((minimum_nonzero - zero) / denominator) if denominator > 0 else None
    tolerance = RANK_TOLERANCE * max(1.0, *(abs(value) for value in errors))
    best_rotation = min(range(TAIL_COUNT), key=lambda rotation: (errors[rotation], rotation))
    zero_rank = 1 + sum(value < zero - tolerance for value in nonzero)
    ties = sum(abs(value - zero) <= tolerance for value in errors)
    return {
        "header_fit": fit,
        "structure_vs_typical_rotation": structure if structure is None or math.isfinite(structure) else None,
        "exact_order_advantage_vs_best_rotation": exact if exact is None or math.isfinite(exact) else None,
        "sse_by_rotation": errors,
        "median_nonzero_rotation_sse": median_nonzero,
        "minimum_nonzero_rotation_sse": minimum_nonzero,
        "best_rotation": best_rotation,
        "zero_rotation_rank": zero_rank,
        "ties_with_zero": ties,
        "tail_aperture_means": tail_levels,
        "tail_bits": tail_bits,
        "undefined_score_reason": None if denominator > 0 else "header-trained bit gain is zero",
    }


def source_artifacts(root: Path, freeze: dict[str, Any], freeze_hash: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    if (freeze.get("schema") != "sdr8266-e4-order-specificity-freeze-v1"
            or freeze.get("status") != "FROZEN_BEFORE_SCORING"
            or freeze.get("claim_class") != "RETROSPECTIVE_DESCRIPTIVE_ONLY"
            or freeze.get("seed_drawn") is not False or freeze.get("physical_operations") != "NONE"):
        raise VerificationError("order-specificity freeze schema/status/scope is invalid")
    inputs = freeze.get("input_artifacts")
    sources = freeze.get("analysis_sources")
    if not isinstance(inputs, list) or not isinstance(sources, list):
        raise VerificationError("freeze lacks input/source identities")
    input_paths = [item.get("path") for item in inputs]
    if sorted(input_paths) != sorted(EXPECTED_INPUT_PATHS):
        raise VerificationError("frozen input source set differs from registered artifacts")
    for item in inputs:
        safe_read(root, item["path"], item["sha256"], f"frozen input {item['path']}")
    expected_source_paths = sorted((METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL))
    source_paths = sorted(item.get("path") for item in sources)
    if source_paths != expected_source_paths:
        raise VerificationError("frozen analysis source set differs from method/runner/oracle/test")
    for item in sources:
        safe_read(root, item["path"], item["sha256"], f"analysis source {item['path']}")
    by_path = {item["path"]: item["sha256"].lower() for item in inputs}
    parent_freeze = read_json(root, EXPECTED_INPUT_PATHS[6], by_path[EXPECTED_INPUT_PATHS[6]], "one-symbol fit freeze")
    parent_result = read_json(root, EXPECTED_INPUT_PATHS[7], by_path[EXPECTED_INPUT_PATHS[7]], "one-symbol fit result")
    if (parent_freeze.get("schema") != "sdr8266-e4-holdout-symbol-history-freeze-v1"
            or parent_freeze.get("dataset", {}).get("records") != 36
            or parent_result.get("schema") != "sdr8266-e4-holdout-symbol-history-v1"):
        raise VerificationError("pinned one-symbol fit artifacts have unexpected identity")
    if parent_result.get("inputs", {}).get("freeze", {}).get("sha256", "").lower() != by_path[EXPECTED_INPUT_PATHS[6]]:
        raise VerificationError("one-symbol result is not bound to its freeze")
    if (freeze.get("dataset", {}).get("manifest_sha256", "").lower() != by_path[EXPECTED_INPUT_PATHS[1]]
            or freeze.get("dataset", {}).get("one_symbol_result_sha256", "").lower() != by_path[EXPECTED_INPUT_PATHS[7]]):
        raise VerificationError("new freeze does not bind exact capture manifest and fits")
    return parent_freeze, parent_result, by_path


def parse_data_row(root: Path, manifest_row: dict[str, Any], fit_row: dict[str, Any], profile_frame: str) -> dict[str, Any]:
    capture_id = manifest_row.get("capture_id")
    for field in ("role", "profile", "block", "pair_id"):
        if fit_row.get(field) != manifest_row.get(field):
            raise VerificationError(f"manifest/replay {field} mismatch for {capture_id}")
    if fit_row.get("capture_id") != capture_id:
        raise VerificationError(f"manifest/replay capture id mismatch for {capture_id}")
    expected = str(manifest_row.get("expected_frame_hex")).lower() if manifest_row.get("role") == "active" else None
    if manifest_row.get("role") == "active" and expected != profile_frame:
        raise VerificationError(f"active scheduled frame differs from frozen profile map for {capture_id}")
    if manifest_row.get("role") == "off" and manifest_row.get("expected_frame_hex") is not None:
        raise VerificationError(f"source-off row has expected transmitted frame for {capture_id}")
    frame = str(fit_row.get("analysis_frame_hex", "")).lower()
    if frame != profile_frame:
        raise VerificationError(f"analysis frame differs from fixed profile frame for {capture_id}")
    if manifest_row.get("role") == "active" and str(fit_row.get("expected_frame_hex", "")).lower() != profile_frame:
        raise VerificationError(f"active fit expected frame mismatch for {capture_id}")
    if manifest_row.get("role") == "off" and fit_row.get("expected_frame_hex") is not None:
        raise VerificationError(f"off fit row contains an expected frame for {capture_id}")
    raw_ref = manifest_row.get("raw", {})
    meta_ref = manifest_row.get("metadata", {})
    sidecar_ref = manifest_row.get("sidecar", {})
    if (fit_row.get("raw_sha256", "").lower() != raw_ref.get("sha256", "").lower()
            or fit_row.get("raw_path") != raw_ref.get("path")):
        raise VerificationError(f"frozen fit raw identity mismatch for {capture_id}")
    if fit_row.get("sample_count") != 1024:
        raise VerificationError(f"frozen fit sample count mismatch for {capture_id}")
    fit = fit_row.get("header_fit")
    if (not isinstance(fit, dict) or isinstance(fit.get("start_sample"), bool)
            or not isinstance(fit.get("start_sample"), int)
            or not isinstance(fit.get("period_samples"), (int, float))
            or not math.isfinite(fit["period_samples"]) or fit["period_samples"] <= 0
            or not all(math.isfinite(fit.get(key, math.nan)) for key in ("score", "threshold", "mark_minus_space"))):
        raise VerificationError(f"invalid existing header fit for {capture_id}")
    e4_raw = safe_read(root, raw_ref["path"], raw_ref["sha256"], f"E4 raw {capture_id}")
    e4_meta_raw = safe_read(root, meta_ref["path"], meta_ref["sha256"], f"E4 metadata {capture_id}")
    sidecar_raw = safe_read(root, sidecar_ref["path"], sidecar_ref["sha256"], f"capture sidecar {capture_id}")
    e4_meta = read_json_bytes(e4_meta_raw, f"E4 metadata {capture_id}")
    sidecar = read_json_bytes(sidecar_raw, f"capture sidecar {capture_id}")
    if (e4_meta.get("format") != "SDR8266-E4U32-v1" or e4_meta.get("endianness") != "little"
            or e4_meta.get("sample_count") != 1024 or e4_meta.get("sample_decimation") != 16
            or e4_meta.get("raw_acquisition_sample_count") != 65536
            or e4_meta.get("raw_register_reads_represented_by_series") != 65536
            or e4_meta.get("raw_sha256", "").lower() != raw_ref["sha256"].lower()):
        raise VerificationError(f"E4 metadata does not match frozen format/count/identity for {capture_id}")
    if (sidecar.get("e4_series", {}).get("raw_file") != PurePosixPath(raw_ref["path"]).name
            or sidecar.get("e4_series", {}).get("raw_sha256", "").lower() != raw_ref["sha256"].lower()
            or sidecar.get("e4_series", {}).get("metadata_file") != PurePosixPath(meta_ref["path"]).name
            or sidecar.get("e4_series", {}).get("metadata_sha256", "").lower() != meta_ref["sha256"].lower()
            or sidecar.get("e4_series", {}).get("sample_count") != 1024
            or sidecar.get("e4_series", {}).get("sample_stride") != 4):
        raise VerificationError(f"capture sidecar E4 binding mismatch for {capture_id}")
    cf32_rel = join_relative(sidecar_ref["path"], sidecar.get("complex_file"))
    cf32_meta_rel = join_relative(sidecar_ref["path"], sidecar.get("metadata_file"))
    cf32_raw = safe_read(root, cf32_rel, sidecar.get("complex_sha256"), f"CF32 raw {capture_id}")
    cf32_meta_raw = safe_read(root, cf32_meta_rel, sidecar.get("metadata_sha256"), f"CF32 metadata {capture_id}")
    cf32_meta = read_json_bytes(cf32_meta_raw, f"CF32 metadata {capture_id}")
    if (cf32_meta.get("sample_count") != 4096
            or cf32_meta.get("capture_mode") != "physical-rx-finite-iq-estimator"
            or cf32_meta.get("estimator_energy_series", {}).get("sample_count") != 1024
            or cf32_meta.get("estimator_energy_series", {}).get("sample_stride") != 4
            or cf32_meta.get("estimator_energy_series", {}).get("raw_sha256", "").lower() != raw_ref["sha256"].lower()):
        raise VerificationError(f"CF32 metadata does not match exact E4 stride for {capture_id}")
    if sha256(cf32_raw).lower() != sidecar.get("complex_sha256", "").lower():
        raise VerificationError(f"CF32 sidecar content hash mismatch for {capture_id}")
    e4 = decode_u32le(e4_raw, 1024, capture_id)
    real, imag = decode_cf32(cf32_raw, 4096, capture_id)
    cf32_log_power: list[float] = []
    for index in range(1024):
        source_index = 4 * index
        power = real[source_index] * real[source_index] + imag[source_index] * imag[source_index]
        if not math.isfinite(power) or power < 0:
            raise VerificationError(f"invalid CF32 magnitude at {capture_id}:{source_index}")
        cf32_log_power.append(math.log1p(power))
    bits = frame_bits(frame)
    e4_levels = aperture_means(e4, fit["start_sample"], fit["period_samples"])
    cf32_levels = aperture_means(cf32_log_power, fit["start_sample"], fit["period_samples"])
    return {
        "capture_id": capture_id,
        "pair_id": manifest_row["pair_id"],
        "block": manifest_row["block"],
        "profile": manifest_row["profile"],
        "sequence": manifest_row["sequence"],
        "active_first": manifest_row["active_first"],
        "role": manifest_row["role"],
        "expected_frame_hex": expected,
        "analysis_frame_hex": frame,
        "analysis_frame_is_placebo": manifest_row["role"] == "off",
        "baseline_exact_frame_and_crc": fit_row.get("baseline_exact_frame_and_crc"),
        "raw_identities": {
            "e4": {"path": raw_ref["path"], "sha256": raw_ref["sha256"].lower()},
            "e4_metadata": {"path": meta_ref["path"], "sha256": meta_ref["sha256"].lower()},
            "capture_sidecar": {"path": sidecar_ref["path"], "sha256": sidecar_ref["sha256"].lower()},
            "cf32": {"path": cf32_rel, "sha256": sidecar["complex_sha256"].lower()},
            "cf32_metadata": {"path": cf32_meta_rel, "sha256": sidecar["metadata_sha256"].lower()},
        },
        "fixed_fit": {
            "source": "e4-holdout-symbol-history-result.json; reused unchanged",
            "start_sample": fit["start_sample"],
            "period_samples": fit["period_samples"],
            "header_score": fit["score"],
            "header_errors": fit["header_errors"],
            "header_accepted": fit["accepted"],
            "threshold": fit["threshold"],
            "mark_minus_space": fit["mark_minus_space"],
            "training_indices": list(TRAIN_INDICES),
            "evaluation_indices": list(range(TAIL_FIRST, TAIL_FIRST + TAIL_COUNT)),
        },
        "observables": {
            "e4": order_scores(e4_levels, frame, "e4"),
            "cf32_log_power_at_e4_stride": order_scores(cf32_levels, frame, "cf32_log_power_at_e4_stride"),
        },
        "frame_bits": bits,
    }


def make_pairs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row["pair_id"], []).append(row)
    if len(grouped) != 18:
        raise VerificationError(f"expected 18 pairs, found {len(grouped)}")
    pairs: list[dict[str, Any]] = []
    for pair_id, members in grouped.items():
        active = [row for row in members if row["role"] == "active"]
        off = [row for row in members if row["role"] == "off"]
        if len(members) != 2 or len(active) != 1 or len(off) != 1:
            raise VerificationError(f"invalid active/off pair {pair_id}")
        if (active[0]["block"] != off[0]["block"] or active[0]["profile"] != off[0]["profile"]
                or active[0]["active_first"] != off[0]["active_first"]):
            raise VerificationError(f"pair schedule mismatch {pair_id}")
        pairs.append({"pair_id": pair_id, "block": active[0]["block"], "profile": active[0]["profile"],
                      "active": active[0], "off": off[0]})
    return sorted(pairs, key=lambda row: (row["block"], row["profile"]))


def value_summary(members: list[dict[str, Any]], domain: str, metric: str) -> dict[str, Any]:
    values = [float(row["observables"][domain][metric]) for row in members
              if isinstance(row["observables"][domain][metric], (int, float))
              and math.isfinite(row["observables"][domain][metric])]
    return {
        "records": len(members),
        "scored": len(values),
        "mean": mean(values),
        "median": median(values),
        "positive_count": sum(value > 0 for value in values),
        "zero_rotation_best_count": sum(row["observables"][domain]["best_rotation"] == 0 for row in members),
        "zero_rotation_rank_one_count": sum(row["observables"][domain]["zero_rotation_rank"] == 1 for row in members),
    }


def metric_summary(rows: list[dict[str, Any]], domain: str, metric: str) -> dict[str, Any]:
    active = [row for row in rows if row["role"] == "active"]
    off = [row for row in rows if row["role"] == "off"]
    pairs = make_pairs(rows)
    differences = [float(pair["active"]["observables"][domain][metric]
                         - pair["off"]["observables"][domain][metric])
                   for pair in pairs]
    return {
        "active": value_summary(active, domain, metric),
        "matched_off_placebo": value_summary(off, domain, metric),
        "paired_active_minus_off": {
            "pairs": len(pairs),
            "scored_pairs": len(differences),
            "mean": mean(differences),
            "median": median(differences),
            "active_greater_count": sum(value > 0 for value in differences),
            "differences": differences,
        },
    }


def build_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for domain in DOMAINS:
        output[domain] = {
            METRICS[0]: metric_summary(rows, domain, METRICS[0]),
            METRICS[1]: metric_summary(rows, domain, METRICS[1]),
            "active_recovery_strata": {},
        }
        for recovered in (True, False):
            members = [row for row in rows if row["role"] == "active"
                       and row["baseline_exact_frame_and_crc"] is recovered]
            key = "baseline_recovered" if recovered else "baseline_failed"
            output[domain]["active_recovery_strata"][key] = {
                "records": len(members),
                METRICS[0]: value_summary(members, domain, METRICS[0]),
                METRICS[1]: value_summary(members, domain, METRICS[1]),
            }
    return output


def compute_report(root: Path = ROOT) -> dict[str, Any]:
    freeze_raw = (root / FREEZE_REL).read_bytes()
    freeze_hash = sha256(freeze_raw)
    freeze = read_json_bytes(freeze_raw, "order-specificity freeze")
    parent_freeze, parent_result, input_by_path = source_artifacts(root, freeze, freeze_hash)
    if freeze.get("profile_frames") != PROFILE_FRAMES:
        raise VerificationError("frozen profile frame map changed")
    plan = read_json(root, EXPECTED_INPUT_PATHS[0], input_by_path[EXPECTED_INPUT_PATHS[0]], "holdout plan")
    manifest = read_json(root, EXPECTED_INPUT_PATHS[1], input_by_path[EXPECTED_INPUT_PATHS[1]], "final capture manifest")
    if len(plan.get("schedule", [])) != 36 or len(manifest.get("records", [])) != 36:
        raise VerificationError("expected 36 scheduled and manifested rows")
    fit_rows = parent_result.get("records", [])
    fit_by_id = {row.get("capture_id"): row for row in fit_rows}
    schedule_by_id = {row.get("capture_id"): row for row in plan["schedule"]}
    if len(fit_by_id) != 36 or len(schedule_by_id) != 36:
        raise VerificationError("fit or plan capture ids are not unique")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for manifest_row in manifest["records"]:
        capture_id = manifest_row.get("capture_id")
        if capture_id in seen:
            raise VerificationError(f"duplicate manifest capture id {capture_id}")
        seen.add(capture_id)
        fit_row = fit_by_id.get(capture_id)
        planned = schedule_by_id.get(capture_id)
        if fit_row is None or planned is None:
            raise VerificationError(f"missing fit/plan row {capture_id}")
        for field in ("sequence", "pair_id", "block", "profile", "role", "active_first", "expected_frame_hex"):
            if manifest_row.get(field) != planned.get(field):
                raise VerificationError(f"plan/manifest {field} mismatch for {capture_id}")
        frame = PROFILE_FRAMES.get(str(manifest_row.get("profile")))
        if frame is None:
            raise VerificationError(f"unknown profile in row {capture_id}")
        rows.append(parse_data_row(root, manifest_row, fit_row, frame))
    rows.sort(key=lambda row: row["sequence"])
    pairs = make_pairs(rows)
    pair_reports = []
    for pair in pairs:
        active, off = pair["active"], pair["off"]
        observable_report = {}
        for domain in DOMAINS:
            active_obs, off_obs = active["observables"][domain], off["observables"][domain]
            observable_report[domain] = {
                "structure_vs_typical_rotation_active_minus_off": (
                    active_obs[METRICS[0]] - off_obs[METRICS[0]]),
                "exact_order_advantage_active_minus_off": (
                    active_obs[METRICS[1]] - off_obs[METRICS[1]]),
                "active_structure_score": active_obs[METRICS[0]],
                "off_placebo_structure_score": off_obs[METRICS[0]],
                "active_exact_order_score": active_obs[METRICS[1]],
                "off_placebo_exact_order_score": off_obs[METRICS[1]],
            }
        pair_reports.append({"pair_id": pair["pair_id"], "block": pair["block"], "profile": pair["profile"],
                             "active_first": active["active_first"], "observables": observable_report})
    recovered = sum(row["role"] == "active" and row["baseline_exact_frame_and_crc"] is True for row in rows)
    failed = sum(row["role"] == "active" and row["baseline_exact_frame_and_crc"] is False for row in rows)
    if recovered != 9 or failed != 9:
        raise VerificationError(f"expected 9 recovered and 9 failed active rows, found {recovered}/{failed}")
    return {
        "schema": "sdr8266-e4-order-specificity-v1",
        "claim_class": "RETROSPECTIVE_DESCRIPTIVE_ONLY",
        "status": "COMPUTED_FROM_FROZEN_INPUTS",
        "physical_operations": "NONE",
        "hardware_accessed": False,
        "serial_accessed": False,
        "radio_emission": False,
        "seed_drawn": False,
        "question": "Does the true scheduled 24-bit tail order predict paired E4 or IQ_EST magnitude beyond scalar level and count-preserving cyclic rotations?",
        "interpretation": "Descriptive sample-domain order scores only; no p-values, confidence intervals, decision gate, RF calibration, or causal mechanism claim.",
        "inputs": {
            "freeze": {"path": FREEZE_REL, "sha256": freeze_hash},
            "artifacts": freeze["input_artifacts"],
            "analysis_sources": freeze["analysis_sources"],
            "holdout": {"records": 36, "active": 18, "matched_off": 18, "pairs": 18, "blocks": 6, "profiles": 3},
            "baseline_recovery_strata": {"active_recovered": recovered, "active_failed": failed,
                                         "off_expected_frame_plus_crc": 0},
            "profile_frames": freeze["profile_frames"],
        },
        "fixed_method": freeze["fixed_method"],
        "summary": build_summary(rows),
        "pairs": pair_reports,
        "records": rows,
        "interpretation_limits": freeze["interpretation_limits"],
    }


def compare_numbers(reference: Any, actual: Any, path: str = "$", tolerance: float = 2e-9,
                    stats: dict[str, Any] | None = None) -> None:
    if stats is None:
        stats = {"numeric_fields": 0, "max_abs_difference": 0.0, "max_relative_difference": 0.0}
    if isinstance(reference, bool) or isinstance(actual, bool):
        if reference != actual:
            raise VerificationError(f"boolean mismatch at {path}: {reference!r} != {actual!r}")
        return
    if isinstance(reference, (int, float)) and isinstance(actual, (int, float)):
        if not math.isfinite(float(reference)) or not math.isfinite(float(actual)):
            if reference != actual:
                raise VerificationError(f"non-finite mismatch at {path}")
            return
        difference = abs(float(reference) - float(actual))
        scale = max(1.0, abs(float(reference)), abs(float(actual)))
        relative = difference / scale
        stats["numeric_fields"] += 1
        stats["max_abs_difference"] = max(stats["max_abs_difference"], difference)
        stats["max_relative_difference"] = max(stats["max_relative_difference"], relative)
        if difference > 1e-8 + tolerance * scale:
            raise VerificationError(f"numeric mismatch at {path}: {reference} != {actual}; abs={difference}")
        return
    if isinstance(reference, dict) and isinstance(actual, dict):
        if set(reference) != set(actual):
            raise VerificationError(f"object keys differ at {path}")
        for key in reference:
            compare_numbers(reference[key], actual[key], f"{path}.{key}", tolerance, stats)
        return
    if isinstance(reference, list) and isinstance(actual, list):
        if len(reference) != len(actual):
            raise VerificationError(f"array length differs at {path}")
        for index, (left, right) in enumerate(zip(reference, actual)):
            compare_numbers(left, right, f"{path}[{index}]", tolerance, stats)
        return
    if reference != actual:
        raise VerificationError(f"value mismatch at {path}: {reference!r} != {actual!r}")


def synthetic_controls() -> dict[str, Any]:
    frame = PROFILE_FRAMES["0"]
    bits = frame_bits(frame)
    tail = bits[TAIL_FIRST:]
    base, gain = 100.0, 20.0
    header = [base + gain * bit for bit in bits[:TAIL_FIRST]]

    def score(tail_values: list[float]) -> dict[str, Any]:
        return order_scores(header + tail_values, frame, "synthetic")

    correct = score([base + gain * bit for bit in tail])
    scalar = score([237.0] * TAIL_COUNT)
    shifted = score([base + gain * bit for bit in rotate(tail, 1)])
    permutation = [7, 2, 19, 0, 14, 4, 22, 11, 1, 17, 9, 23,
                   5, 18, 13, 3, 21, 10, 6, 16, 8, 20, 12, 15]
    shuffled_bits = [tail[index] for index in permutation]
    shuffled = score([base + gain * bit for bit in shuffled_bits])
    if not (correct["best_rotation"] == 0
            and correct["structure_vs_typical_rotation"] > 0
            and correct["exact_order_advantage_vs_best_rotation"] > 0):
        raise VerificationError("correct ASK synthetic control failed")
    if not (abs(scalar["structure_vs_typical_rotation"]) < 1e-12
            and abs(scalar["exact_order_advantage_vs_best_rotation"]) < 1e-12
            and scalar["ties_with_zero"] == 24):
        raise VerificationError("scalar-only synthetic control failed")
    if not (shifted["best_rotation"] == 1
            and abs(shifted["structure_vs_typical_rotation"]) < 1e-12
            and shifted["exact_order_advantage_vs_best_rotation"] < 0):
        raise VerificationError("one-symbol-shift synthetic control failed")
    if (sum(shuffled_bits) != sum(tail)
            or any(shuffled_bits == rotate(tail, amount) for amount in range(TAIL_COUNT))
            or shuffled["best_rotation"] == 0
            or shuffled["exact_order_advantage_vs_best_rotation"] >= 0):
        raise VerificationError("fixed shuffled-order synthetic control failed")
    return {
        "scalar_only": {"structure_score": scalar["structure_vs_typical_rotation"],
                        "exact_order_score": scalar["exact_order_advantage_vs_best_rotation"],
                        "best_rotation": scalar["best_rotation"], "ties_with_zero": scalar["ties_with_zero"]},
        "correct_ask": {"structure_score": correct["structure_vs_typical_rotation"],
                        "exact_order_score": correct["exact_order_advantage_vs_best_rotation"],
                        "best_rotation": correct["best_rotation"]},
        "one_symbol_shift": {"structure_score": shifted["structure_vs_typical_rotation"],
                             "exact_order_score": shifted["exact_order_advantage_vs_best_rotation"],
                             "best_rotation": shifted["best_rotation"]},
        "fixed_shuffled_order": {"mark_count": sum(shuffled_bits),
                                 "structure_score": shuffled["structure_vs_typical_rotation"],
                                 "exact_order_score": shuffled["exact_order_advantage_vs_best_rotation"],
                                 "best_rotation": shuffled["best_rotation"]},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-report", type=Path, required=True,
                        help="Node output to verify against an independently recomputed report")
    args = parser.parse_args()
    synthetic = synthetic_controls()
    expected = compute_report()
    try:
        actual = json.loads(args.node_report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise VerificationError(f"cannot read Node report: {error}") from error
    stats = {"numeric_fields": 0, "max_abs_difference": 0.0, "max_relative_difference": 0.0}
    compare_numbers(expected, actual, stats=stats)
    print(json.dumps({"status": "PASS", "numeric_fields": stats["numeric_fields"],
                      "max_abs_difference": stats["max_abs_difference"],
                      "max_relative_difference": stats["max_relative_difference"],
                      "records": len(expected["records"]), "pairs": len(expected["pairs"]),
                      "synthetic_controls": synthetic}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerificationError as error:
        print(f"ERROR: {error}")
        raise SystemExit(1)
