#!/usr/bin/env python3
"""Independent standard-library replay for the E4 symbol-history model receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np


EXPECTED_REVISION = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
EXPECTED_ARCHIVE_SHA256 = "cb67f9a2b9359741f4b96e444f620e729443bbc264f4f95dcd6ed9c173f27464"
EXPECTED_INPUTS_SHA256 = "9e5fb26852bf0c69894a33800a045dd8b8b1138e6de9b4be06a1a9cd7d7a1889"
PROFILE_FRAMES = {0: "55d301a5f5", 1: "55d3023c0c", 2: "55d3039646"}
TRAIN_INDICES = tuple(range(1, 15))
PRED_EVAL_INDICES = tuple(range(16, 40))
SUCC_EVAL_INDICES = tuple(range(16, 39))
APERTURE = 0.6
SSE_ZERO_FLOOR = 1e-18
EXPECTED_NUMPY_VERSION = "2.5.5"
MODEL_SPECIFICATION = {
    "bit_order": "MSB first per byte",
    "training_indices": "k=1..14 for every model",
    "M0": "a + g*b[k]",
    "M1_predecessor": "a + g*b[k] + h*b[k-1]",
    "M1_successor": "a + g*b[k] + h*b[k+1]",
    "predecessor_evaluation_indices": "k=16..39",
    "successor_evaluation_indices": "k=16..38",
    "metric": "G = 1 - SSE(M1)/SSE(M0), undefined if M0 SSE is non-finite or <= 1e-18 raw-units-squared",
    "node_solver": "direct normal equations with partial pivoting",
    "independent_python_solver": "numpy.linalg.lstsq with rcond=None (SVD-backed path)",
    "numpy_version": EXPECTED_NUMPY_VERSION,
    "inference": "descriptive summaries by overall/profile/block/profile-by-block and paired active-minus-off; no p-values, confidence intervals, or gate",
}


class VerificationError(RuntimeError):
    """Raised when pinned evidence or replay outputs do not agree."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.decode("utf-8").replace("\r\n", "\n").encode("utf-8"))


def _source_identity(lab_root: Path, relative: str) -> dict[str, str]:
    raw = (lab_root / relative).read_bytes()
    return {"path": relative, "sha256": _canonical_text_sha256(raw)}


def _exact_source_identity(lab_root: Path, relative: str) -> dict[str, str]:
    raw = (lab_root / relative).read_bytes()
    return {"path": relative, "sha256": _sha256(raw)}


def _read_json(path: Path) -> tuple[bytes, dict[str, Any]]:
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise VerificationError(f"expected JSON object: {path}")
    return raw, value


def _safe_read(root: Path, relative: str, expected_hash: str, label: str) -> bytes:
    normalized = relative.replace("\\", "/")
    parts = PurePosixPath(normalized).parts
    if (not normalized or PurePosixPath(normalized).is_absolute()
            or any(part in ("", ".", "..") for part in parts)
            or (parts and ":" in parts[0])):
        raise VerificationError(f"unsafe evidence path for {label}: {relative}")
    root_real = root.resolve()
    candidate = root_real.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root_real)
    except ValueError as error:
        raise VerificationError(f"evidence path escapes root: {relative}") from error
    raw = candidate.read_bytes()
    digest = _sha256(raw)
    if digest.lower() != expected_hash.lower():
        raise VerificationError(f"SHA-256 mismatch for {label}: {relative}")
    return raw


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def frame_bits(frame_hex: str) -> list[int]:
    try:
        frame = bytes.fromhex(frame_hex)
    except ValueError as error:
        raise VerificationError("invalid planned frame hex") from error
    if len(frame) != 5:
        raise VerificationError("planned frame must be five bytes")
    return [(byte >> shift) & 1 for byte in frame for shift in range(7, -1, -1)]


def aperture_levels(samples: list[int], fit: dict[str, Any]) -> list[float]:
    if len(samples) != 1024:
        raise VerificationError("expected exactly 1024 E4 samples")
    start = fit.get("start_sample")
    period = fit.get("period_samples")
    if isinstance(start, bool) or not isinstance(start, int):
        raise VerificationError("frozen fit start must be an integer")
    if isinstance(period, bool) or not isinstance(period, (int, float)) or not math.isfinite(period) or period <= 0:
        raise VerificationError("frozen fit period must be finite and positive")
    prefix = [0.0]
    for sample in samples:
        prefix.append(prefix[-1] + sample)

    def integral(position: float) -> float:
        index = math.floor(position)
        if index < 0 or index > len(samples):
            raise VerificationError("aperture outside E4 capture")
        if index == len(samples):
            return prefix[index]
        return prefix[index] + (position - index) * samples[index]

    levels = []
    for symbol in range(40):
        low = start + (symbol + (1.0 - APERTURE) / 2.0) * float(period)
        high = low + APERTURE * float(period)
        if low < 0 or high > len(samples):
            raise VerificationError("aperture outside E4 capture")
        levels.append((integral(high) - integral(low)) / (high - low))
    return levels


def _fit_ols(levels: list[float], bits: list[int], kind: str) -> dict[str, Any]:
    if kind not in ("static", "predecessor", "successor"):
        raise VerificationError(f"unknown model {kind}")
    rows = []
    targets = []
    for k in TRAIN_INDICES:
        if kind == "predecessor":
            row = [1.0, float(bits[k]), float(bits[k - 1])]
        elif kind == "successor":
            row = [1.0, float(bits[k]), float(bits[k + 1])]
        else:
            row = [1.0, float(bits[k])]
        rows.append(row)
        targets.append(levels[k])
    design = np.asarray(rows, dtype=np.float64)
    observations = np.asarray(targets, dtype=np.float64)
    coefficients_array, _residuals, rank, _singular_values = np.linalg.lstsq(design, observations, rcond=None)
    if int(rank) != design.shape[1]:
        raise VerificationError("header-only regression design is rank deficient")
    coefficients = [float(value) for value in coefficients_array]
    train_sse = 0.0
    for row, target in zip(rows, targets):
        prediction = 0.0
        for value, coefficient in zip(row, coefficients):
            prediction += value * coefficient
        train_sse += (target - prediction) ** 2
    return {"coefficients": coefficients, "train_sse": train_sse, "train_count": len(rows), "kind": kind}


def _predict(bits: list[int], model: dict[str, Any], k: int) -> float:
    coefficients = model["coefficients"]
    prediction = coefficients[0] + coefficients[1] * bits[k]
    if model["kind"] == "predecessor":
        prediction += coefficients[2] * bits[k - 1]
    elif model["kind"] == "successor":
        prediction += coefficients[2] * bits[k + 1]
    return prediction


def _sse(levels: list[float], bits: list[int], model: dict[str, Any], indices: tuple[int, ...]) -> float:
    total = 0.0
    for k in indices:
        total += (levels[k] - _predict(bits, model, k)) ** 2
    return total


def model_output(levels: list[float], bits: list[int]) -> dict[str, Any]:
    if len(levels) != 40 or len(bits) != 40:
        raise VerificationError("model requires exactly 40 symbol observations and bits")
    static = _fit_ols(levels, bits, "static")
    predecessor = _fit_ols(levels, bits, "predecessor")
    successor = _fit_ols(levels, bits, "successor")
    static_pre_sse = _sse(levels, bits, static, PRED_EVAL_INDICES)
    pred_sse = _sse(levels, bits, predecessor, PRED_EVAL_INDICES)
    static_succ_sse = _sse(levels, bits, static, SUCC_EVAL_INDICES)
    succ_sse = _sse(levels, bits, successor, SUCC_EVAL_INDICES)

    def gain(base: float, candidate: float) -> float | None:
        if not math.isfinite(base) or base <= SSE_ZERO_FLOOR or not math.isfinite(candidate):
            return None
        return 1.0 - candidate / base

    def coefficient_summary(model: dict[str, Any]) -> dict[str, Any]:
        coefficients = model["coefficients"]
        neighbor = coefficients[2] if len(coefficients) == 3 else None
        return {
            "intercept": coefficients[0],
            "current_bit": coefficients[1],
            "neighbor_bit": neighbor,
            "neighbor_to_current_ratio": neighbor / coefficients[1] if neighbor is not None and coefficients[1] != 0 else None,
            "header_train_sse": model["train_sse"],
            "header_train_symbols": model["train_count"],
        }

    return {
        "m0_coefficients": coefficient_summary(static),
        "predecessor_coefficients": coefficient_summary(predecessor),
        "successor_coefficients": coefficient_summary(successor),
        "predecessor_eval_symbols": len(PRED_EVAL_INDICES),
        "m0_predecessor_eval_sse": static_pre_sse,
        "m1_predecessor_eval_sse": pred_sse,
        "predecessor_relative_sse_reduction": gain(static_pre_sse, pred_sse),
        "successor_eval_symbols": len(SUCC_EVAL_INDICES),
        "m0_successor_eval_sse": static_succ_sse,
        "m1_successor_eval_sse": succ_sse,
        "successor_relative_sse_reduction": gain(static_succ_sse, succ_sse),
    }


def _close(left: Any, right: Any, tolerance: float = 1e-10) -> bool:
    return (isinstance(left, (float, int)) and not isinstance(left, bool)
            and isinstance(right, (float, int)) and not isinstance(right, bool)
            and math.isfinite(float(left)) and math.isfinite(float(right))
            and abs(float(left) - float(right)) <= tolerance * max(1.0, abs(float(left)), abs(float(right))))


def _assert_profile_capture(capture: dict[str, Any], input_row: dict[str, Any], archived: dict[str, Any], base_row: dict[str, Any]) -> None:
    e4 = capture.get("e4_series")
    if (not isinstance(e4, dict) or str(e4.get("raw_sha256", "")).lower() != input_row["sha256"].lower()
            or e4.get("sample_count") != input_row["sample_count"]
            or not _close(e4.get("sample_rate_hz_derived"), input_row["sample_rate"])):
        raise VerificationError(f"sidecar E4 identity mismatch: {input_row['path']}")
    if (capture.get("receiver_prepared_before_capture") is not True
            or capture.get("receiver_gain_profile_requested") != "sp8esa-rf0-vga0"
            or capture.get("receiver_preparation", {}).get("gain_profile") != "sp8esa-rf0-vga0"
            or capture.get("receiver_preparation", {}).get("readback_verified") is not True
            or capture.get("receiver_preparation", {}).get("rf_gain_code") != 0
            or capture.get("receiver_preparation", {}).get("vga_gain_code") != 0):
        raise VerificationError(f"receiver preparation mismatch: {input_row['path']}")
    role = "off" if input_row["role"] == "baseline" else input_row["role"]
    if archived.get("role") != role or base_row.get("role") != role or base_row.get("profile") != input_row.get("profile"):
        raise VerificationError(f"archive/DSP/base role mismatch: {input_row['path']}")
    if input_row.get("expected", "").lower() != PROFILE_FRAMES.get(input_row.get("profile")):
        raise VerificationError(f"planned profile frame mismatch: {input_row['path']}")
    if role == "active":
        control = capture.get("transmission_control", {})
        config = control.get("configuration", {})
        if (config.get("frame_profile_id") != input_row["profile"]
                or str(config.get("frame_hex", "")).lower() != input_row["expected"].lower()
                or control.get("frame_complete_verified") is not True
                or control.get("start_verified") is not True
                or control.get("stop_verified") is not True
                or control.get("final_info", {}).get("radio") != "off"
                or control.get("final_info", {}).get("shutdown_checks_passed") is not True):
            raise VerificationError(f"active source evidence mismatch: {input_row['path']}")
    elif capture.get("transmitter_state_verified_off") is not True or capture.get("firmware", {}).get("radio") != "off":
        raise VerificationError(f"source-off evidence mismatch: {input_row['path']}")


def _summarize(rows: list[dict[str, Any]], model_name: str) -> dict[str, Any]:
    active_field = f"active_{model_name}_gain"
    off_field = f"off_{model_name}_gain"
    delta_field = f"active_minus_off_{model_name}_gain"
    active = [row[active_field] for row in rows if row[active_field] is not None]
    off = [row[off_field] for row in rows if row[off_field] is not None]
    delta = [row[delta_field] for row in rows if row[delta_field] is not None]
    return {
        "pair_count": len(rows),
        "active_mean_gain": _mean(active),
        "active_median_gain": _median(active),
        "off_mean_gain": _mean(off),
        "off_median_gain": _median(off),
        "mean_active_minus_off_gain": _mean(delta),
        "median_active_minus_off_gain": _median(delta),
        "pairs_active_gain_gt_off_gain": sum(value > 0 for value in delta),
        "undefined_gain_pairs": len(rows) - len(delta),
    }


def _summarize_group(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    return {"pair_count": len(pairs), "predecessor": _summarize(pairs, "predecessor"), "successor": _summarize(pairs, "successor")}


def _group_pairs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for row in records:
        groups.setdefault((row["block"], row["profile"]), []).append(row)
    if len(groups) != 9:
        raise VerificationError("expected nine block/profile cells")
    pairs = []
    for (block, profile), members in groups.items():
        if len(members) != 2:
            raise VerificationError(f"expected one matched pair in block {block}, profile {profile}")
        active = next((row for row in members if row["role"] == "active"), None)
        off = next((row for row in members if row["role"] == "off"), None)
        if active is None or off is None:
            raise VerificationError(f"missing active/off in block {block}, profile {profile}")
        pred_active = active["model"]["predecessor_relative_sse_reduction"]
        pred_off = off["model"]["predecessor_relative_sse_reduction"]
        succ_active = active["model"]["successor_relative_sse_reduction"]
        succ_off = off["model"]["successor_relative_sse_reduction"]
        pairs.append({
            "block": block,
            "profile": profile,
            "active_path": active["path"],
            "off_path": off["path"],
            "active_predecessor_gain": pred_active,
            "off_predecessor_gain": pred_off,
            "active_minus_off_predecessor_gain": pred_active - pred_off if pred_active is not None and pred_off is not None else None,
            "active_successor_gain": succ_active,
            "off_successor_gain": succ_off,
            "active_minus_off_successor_gain": succ_active - succ_off if succ_active is not None and succ_off is not None else None,
        })
    return sorted(pairs, key=lambda row: (row["block"], row["profile"]))


def analyze(synthesis_root: Path, lab_root: Path) -> dict[str, Any]:
    if np.__version__ != EXPECTED_NUMPY_VERSION:
        raise VerificationError(f"NumPy {EXPECTED_NUMPY_VERSION} is required, got {np.__version__}")
    lab_root = lab_root.resolve()
    synthesis_root = synthesis_root.resolve()
    receipt_rel = "research/receiver-inference-002/e4-repeat-shape-receipt.json"
    archive_rel = "research/receiver-inference-002/archive.json"
    inputs_rel = "evidence/derived/sdr-renaissance-001/dsp-inputs.json"
    method_rel = "research/receiver-inference-002/E4-SYMBOL-HISTORY-METHOD.md"
    node_rel = "research/receiver-inference-002/e4_symbol_history_model.mjs"
    oracle_rel = "tests/e4_symbol_history_oracle.py"
    freeze_rel = "research/receiver-inference-002/e4-symbol-history-freeze.json"
    _, receipt = _read_json(lab_root / receipt_rel)
    archive_bytes, archive = _read_json(lab_root / archive_rel)
    inputs_bytes, input_manifest = _read_json(lab_root / inputs_rel)
    _, freeze = _read_json(lab_root / freeze_rel)

    if (receipt.get("schema") != "sdr8266-e4-repeat-shape-replay-v1"
            or receipt.get("inputs", {}).get("synthesis_revision") != EXPECTED_REVISION
            or receipt.get("inputs", {}).get("group") != "randomized_matrix"
            or receipt.get("inputs", {}).get("records") != 18
            or len(receipt.get("records", [])) != 18):
        raise VerificationError("unexpected frozen base replay receipt")
    archive_hash = _canonical_text_sha256(archive_bytes)
    inputs_hash = _canonical_text_sha256(inputs_bytes)
    if (archive_hash != EXPECTED_ARCHIVE_SHA256 or inputs_hash != EXPECTED_INPUTS_SHA256
            or receipt.get("inputs", {}).get("archive_manifest", {}).get("sha256") != archive_hash
            or receipt.get("inputs", {}).get("dsp_input_manifest", {}).get("sha256") != inputs_hash):
        raise VerificationError("pinned archive or DSP input manifest changed")
    if input_manifest.get("source_commit") != EXPECTED_REVISION:
        raise VerificationError("DSP input synthesis revision changed")
    if input_manifest.get("receiver_options") != {"aperture": 0.6, "minimumScore": 0.65, "clockRange": 0.03, "clockSteps": 61}:
        raise VerificationError("frozen receiver options changed")
    if (freeze.get("schema") != "sdr8266-e4-symbol-history-freeze-v1"
            or freeze.get("status") != "FROZEN_BEFORE_REPLAY"
            or freeze.get("archive_manifest_sha256") != archive_hash
            or freeze.get("dsp_input_manifest_sha256") != inputs_hash
            or freeze.get("base_receipt_sha256") != _exact_source_identity(lab_root, receipt_rel)["sha256"]):
        raise VerificationError("pre-replay source freeze does not match inputs")
    if freeze.get("model_specification") != MODEL_SPECIFICATION:
        raise VerificationError("frozen model specification differs from the independent oracle constants")
    current_sources = {method_rel, node_rel, oracle_rel}
    analysis_rows = freeze.get("analysis_sources", [])
    analysis_paths = [source.get("path") for source in analysis_rows]
    if (len(analysis_rows) != len(current_sources)
            or len(set(analysis_paths)) != len(analysis_paths)
            or set(analysis_paths) != current_sources):
        raise VerificationError("pre-replay freeze has the wrong analysis source count")
    for source in analysis_rows:
        actual = _exact_source_identity(lab_root, source["path"])
        if source["path"] not in current_sources or actual["sha256"] != source.get("sha256", "").lower():
            raise VerificationError(f"analysis source changed after freeze: {source.get('path')}")
    test_rel = "tests/test_e4_symbol_history_model.py"
    qualification_sources = {test_rel, receipt_rel}
    qualification_rows = freeze.get("qualification_sources", [])
    qualification_paths = [source.get("path") for source in qualification_rows]
    if (len(qualification_rows) != len(qualification_sources)
            or len(set(qualification_paths)) != len(qualification_paths)
            or set(qualification_paths) != qualification_sources):
        raise VerificationError("pre-replay freeze has the wrong qualification source paths")
    for source in qualification_rows:
        actual = _exact_source_identity(lab_root, source["path"])
        if actual["sha256"] != source.get("sha256", "").lower():
            raise VerificationError(f"qualification source changed after freeze: {source.get('path')}")

    for pinned in receipt.get("source_files", []):
        current = _source_identity(lab_root, pinned["path"])
        if current["sha256"] != pinned["sha256"].lower():
            raise VerificationError(f"base receipt source changed: {pinned['path']}")
    archive_rows = [row for row in archive.get("records", []) if row.get("format") == "e4u32" and row.get("group") == "randomized_matrix"]
    input_rows = [row for row in input_manifest.get("receivers", []) if row.get("label") == "randomized_matrix"]
    archive_by_path = {row["path"]: row for row in archive_rows}
    input_by_path = {row["path"]: row for row in input_rows}
    if len(archive_rows) != 18 or len(input_rows) != 18 or len(archive_by_path) != 18 or len(input_by_path) != 18:
        raise VerificationError("expected exactly 18 unique randomized-matrix E4 records")

    records = []
    for base_row in receipt["records"]:
        input_row = input_by_path.get(base_row["path"])
        archived = archive_by_path.get(base_row["path"])
        if input_row is None or archived is None:
            raise VerificationError(f"base receipt path absent from archive/DSP manifest: {base_row['path']}")
        if (base_row.get("sha256", "").lower() != input_row["sha256"].lower()
                or archived.get("sha256", "").lower() != input_row["sha256"].lower()
                or base_row.get("sample_count") != input_row.get("sample_count")
                or archived.get("count") != input_row.get("sample_count")
                or archived.get("revision") != EXPECTED_REVISION or archived.get("root") != "synthesis"
                or not _close(base_row.get("sample_rate_hz_reported"), input_row.get("sample_rate"))
                or not _close(archived.get("reportedSampleRate"), input_row.get("sample_rate"))):
            raise VerificationError(f"archive/DSP/base-receipt identity mismatch: {base_row['path']}")
        raw = _safe_read(synthesis_root, input_row["path"], input_row["sha256"], "raw E4")
        if len(raw) != input_row["sample_count"] * 4:
            raise VerificationError(f"E4 count/length mismatch: {input_row['path']}")
        samples = [unpacked[0] for unpacked in struct.iter_unpack("<I", raw)]
        sidecar = _safe_read(synthesis_root, input_row["capture"], input_row["capture_receipt_sha256"], "capture sidecar")
        capture = json.loads(sidecar.decode("utf-8"))
        _assert_profile_capture(capture, input_row, archived, base_row)
        if (base_row.get("capture_sidecar") != input_row.get("capture")
                or base_row.get("capture_sidecar_sha256", "").lower() != input_row.get("capture_receipt_sha256", "").lower()):
            raise VerificationError(f"capture sidecar not bound in base receipt: {input_row['path']}")
        fit = base_row.get("header_fit")
        if (not isinstance(fit, dict) or not isinstance(fit.get("start_sample"), int)
                or not isinstance(fit.get("period_samples"), (int, float))
                or not isinstance(fit.get("threshold"), (int, float))
                or not isinstance(fit.get("mark_minus_space"), (int, float))
                or fit["mark_minus_space"] == 0):
            raise VerificationError(f"invalid frozen header fit: {input_row['path']}")
        levels = aperture_levels(samples, fit)
        profile = input_row["profile"]
        model = model_output(levels, frame_bits(PROFILE_FRAMES[profile]))
        records.append({
            "block": base_row["block"],
            "profile": base_row["profile"],
            "role": base_row["role"],
            "path": base_row["path"],
            "sha256": base_row["sha256"].lower(),
            "sample_count": base_row["sample_count"],
            "header_fit": {
                "start_sample": fit["start_sample"],
                "period_samples": fit["period_samples"],
                "score": fit["score"],
                "accepted": fit["accepted"],
                "threshold": fit["threshold"],
                "mark_minus_space": fit["mark_minus_space"],
            },
            "model": model,
        })
    records.sort(key=lambda row: (row["block"], row["profile"], 0 if row["role"] == "active" else 1))
    if sum(row["role"] == "active" for row in records) != 9 or sum(row["role"] == "off" for row in records) != 9:
        raise VerificationError("expected nine active and nine matched-off records")
    pairs = _group_pairs(records)
    by_profile = [{"profile": profile, **_summarize_group([row for row in pairs if row["profile"] == profile])}
                  for profile in (0, 1, 2)]
    by_block = [{"block": block, **_summarize_group([row for row in pairs if row["block"] == block])}
                for block in (1, 2, 3)]
    return {
        "schema": "sdr8266-e4-symbol-history-model-v1",
        "claim_class": "RETROSPECTIVE_DESCRIPTIVE_ONLY",
        "physical_operations": "NONE; no hardware, serial ports, capture, seed, or transmission used",
        "hardware_accessed": False,
        "radio_emission": False,
        "method": {
            "training_indices": list(TRAIN_INDICES),
            "predecessor_eval_indices": list(PRED_EVAL_INDICES),
            "successor_eval_indices": list(SUCC_EVAL_INDICES),
            "bit_order": "MSB first per byte",
            "observed_units": "raw unsigned E4 register aperture means",
            "fit": "ordinary least squares with intercept; M0 and both M1 models use the same header-only symbols k=1..14",
            "node_solver": "direct normal equations with partial pivoting",
            "independent_python_solver": "numpy.linalg.lstsq with rcond=None (SVD-backed path)",
            "numpy_version": EXPECTED_NUMPY_VERSION,
            "gain": "G = 1 - SSE(M1)/SSE(M0); undefined if matched M0 tail SSE is non-finite or <= 1e-18 raw-units-squared",
            "inference": "descriptive means and matched pairs only; no p-values, confidence intervals, or PASS/FAIL gate",
        },
        "interpretation_limits": [
            "The data are one historical randomized-matrix capture series; prior descriptive analyses exist.",
            "Source-off fits inherit best-header-selection bias and serve only as a descriptive placebo.",
            "A predecessor or successor improvement is a sample-domain prediction result and does not identify estimator memory, aperture phase, receiver state, or another physical cause.",
            "The E4 values are uncalibrated derived-register means; reported sample cadence is not an independent RF sample clock.",
            "No absolute RF amplitude, coherent complex-I/Q meaning, transfer function, or cross-session replication is inferred.",
        ],
        "provenance": {
            "synthesis_revision": EXPECTED_REVISION,
            "archive_manifest_sha256": EXPECTED_ARCHIVE_SHA256,
            "dsp_input_manifest_sha256": EXPECTED_INPUTS_SHA256,
            "base_receipt": _exact_source_identity(lab_root, receipt_rel),
            "pre_replay_freeze": _exact_source_identity(lab_root, freeze_rel),
            "method": _exact_source_identity(lab_root, method_rel),
            "node_analysis": _exact_source_identity(lab_root, node_rel),
            "python_oracle": _exact_source_identity(lab_root, oracle_rel),
            "qualification_sources": qualification_rows,
            "base_receipt_source_files": receipt["source_files"],
            "input_records": [{"path": row["path"], "sha256": row["sha256"]} for row in records],
        },
        "summary": {
            "record_count": len(records),
            "pair_count": len(pairs),
            "active_records": 9,
            "matched_off_records": 9,
            "predecessor": _summarize(pairs, "predecessor"),
            "successor": _summarize(pairs, "successor"),
        },
        "by_profile": by_profile,
        "by_block": by_block,
        "by_profile_block": pairs,
        "pairs": pairs,
        "records": records,
    }


def synthetic_self_test() -> dict[str, Any]:
    bits = frame_bits(PROFILE_FRAMES[0])

    def generate(direction: str, intercept: float, direct: float, history: float) -> list[float]:
        result = []
        for k, bit in enumerate(bits):
            if direction == "predecessor":
                neighbor = bits[k - 1] if k else 0
            elif direction == "successor":
                neighbor = bits[k + 1] if k < 39 else 0
            else:
                neighbor = 0
            result.append(intercept + direct * bit + history * neighbor)
        return result

    static = model_output(generate("static", 7, 3, 0), bits)
    predecessor = model_output(generate("predecessor", 7, 3, 1.25), bits)
    successor = model_output(generate("successor", 7, 3, -0.9), bits)
    if static["m0_predecessor_eval_sse"] >= 1e-18 or static["predecessor_relative_sse_reduction"] is not None:
        raise VerificationError("static-only synthetic control failed")
    if predecessor["m1_predecessor_eval_sse"] >= 1e-18 or predecessor["predecessor_relative_sse_reduction"] is None or predecessor["predecessor_relative_sse_reduction"] <= 0.99:
        raise VerificationError("known predecessor synthetic control failed")
    if successor["m1_successor_eval_sse"] >= 1e-18 or successor["successor_relative_sse_reduction"] is None or successor["successor_relative_sse_reduction"] <= 0.99:
        raise VerificationError("known successor synthetic control failed")
    return {"checks": 6, "static_only": "PASS", "predecessor_carryover": "PASS", "successor_phase_control": "PASS"}


def _compare(actual: Any, expected: Any, label: str, stats: dict[str, int]) -> None:
    if isinstance(expected, bool) or expected is None or isinstance(expected, str):
        if actual != expected:
            raise VerificationError(f"receipt mismatch at {label}: {actual!r} != {expected!r}")
        return
    if isinstance(expected, (int, float)):
        if isinstance(expected, int) and not isinstance(expected, bool):
            if actual != expected:
                raise VerificationError(f"receipt mismatch at {label}: {actual!r} != {expected!r}")
        elif not math.isclose(float(actual), float(expected), rel_tol=2e-8, abs_tol=1e-6):
            raise VerificationError(f"numeric receipt mismatch at {label}: {actual!r} vs {expected!r}")
        difference = abs(float(actual) - float(expected))
        stats["maximum_absolute_difference"] = max(stats.get("maximum_absolute_difference", 0.0), difference)
        stats["maximum_relative_difference"] = max(
            stats.get("maximum_relative_difference", 0.0),
            difference / max(abs(float(expected)), 1e-12),
        )
        stats["numeric_fields"] += 1
        return
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise VerificationError(f"receipt list mismatch at {label}")
        for index, (left, right) in enumerate(zip(actual, expected)):
            _compare(left, right, f"{label}[{index}]", stats)
        return
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise VerificationError(f"receipt object keys mismatch at {label}")
        for key in expected:
            _compare(actual[key], expected[key], f"{label}.{key}", stats)
        return
    raise VerificationError(f"unsupported receipt value at {label}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthesis_root", type=Path)
    parser.add_argument("lab_root", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    report = analyze(args.synthesis_root, args.lab_root)
    expected = json.loads(args.receipt.read_text(encoding="utf-8"))
    stats = {"numeric_fields": 0, "maximum_absolute_difference": 0.0, "maximum_relative_difference": 0.0}
    _compare(report, expected, "receipt", stats)
    controls = synthetic_self_test()
    print(json.dumps({"status": "PASS", "independent_replay": "PASS", "synthetic_controls": controls,
                      "compared_numeric_fields": stats["numeric_fields"],
                      "maximum_absolute_difference": stats["maximum_absolute_difference"],
                      "maximum_relative_difference": stats["maximum_relative_difference"],
                      "oracle_tolerance": {"relative": 2e-8, "absolute": 1e-6},
                      "summary": report["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
