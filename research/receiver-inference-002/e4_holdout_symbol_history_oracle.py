#!/usr/bin/env python3
"""Independent NumPy replay of the retrospective E4 holdout history model."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import struct
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
METHOD_REL = "research/receiver-inference-002/E4-HOLDOUT-SYMBOL-HISTORY-METHOD.md"
SCRIPT_REL = "research/receiver-inference-002/e4_holdout_symbol_history.mjs"
ORACLE_REL = "research/receiver-inference-002/e4_holdout_symbol_history_oracle.py"
TEST_REL = "tests/test_e4_holdout_symbol_history.py"
FREEZE_REL = "research/receiver-inference-002/e4-holdout-symbol-history-freeze.json"
PREVIOUS_FREEZE_REL = "research/receiver-inference-002/e4-holdout-symbol-history-freeze-prequalification.json"
PREVIOUS_RESULT_REL = "research/receiver-inference-002/e4-holdout-symbol-history-result-prequalification.json"
BASE_FREEZE_REL = "research/receiver-inference-002/e4-symbol-history-freeze.json"
BASE_RESULT_REL = "research/receiver-inference-002/e4-symbol-history-result.json"
PLAN_REL = "research/receiver-inference-002/e4-prospective-holdout-plan.json"
MANIFEST_REL = "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.final.json"
ADAPTED_MANIFEST_REL = "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/capture-manifest.replay-adapter.json"
ADAPTER_REL = "tools/e4_holdout_replay_adapter.py"
TEMPLATES_REL = "research/receiver-inference-002/e4-prospective-templates.json"
INVOCATION_REL = "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay-invocation.json"
BASELINE_REL = "evidence/physical/receiver-inference-002/e4-holdout-20261203T0732Z/capture/e4-prospective-replay.json"
PROSPECTIVE_REL = "research/receiver-inference-002/e4_prospective_holdout.mjs"
MODEL_REL = "research/receiver-inference-002/e4_symbol_history_model.mjs"
PY_MODEL_REL = "tests/e4_symbol_history_oracle.py"
CORE_REL = "research/receiver-inference-002/core.mjs"
REPEAT_REL = "research/receiver-inference-002/repeat_shape.mjs"
DSP_REL = "tools/research_estimator_dsp.mjs"
INPUT_REL = [PLAN_REL, MANIFEST_REL, ADAPTED_MANIFEST_REL, ADAPTER_REL, TEMPLATES_REL, INVOCATION_REL, BASELINE_REL,
             BASE_FREEZE_REL, BASE_RESULT_REL, PREVIOUS_FREEZE_REL, PREVIOUS_RESULT_REL,
             PROSPECTIVE_REL, CORE_REL, REPEAT_REL, DSP_REL, MODEL_REL, PY_MODEL_REL]
ANALYSIS_REL = [METHOD_REL, SCRIPT_REL, ORACLE_REL, TEST_REL]
ORACLE_MODULE_PATH = ROOT / PY_MODEL_REL
SPEC = importlib.util.spec_from_file_location("e4_symbol_history_base_oracle", ORACLE_MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("could not load the independently pinned base model oracle")
BASE_MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BASE_MODEL)
EXPECTED_NUMPY_VERSION = getattr(BASE_MODEL, "EXPECTED_NUMPY_VERSION", None)
if EXPECTED_NUMPY_VERSION is None or np.__version__ != EXPECTED_NUMPY_VERSION:
    raise RuntimeError(f"NumPy {EXPECTED_NUMPY_VERSION} is required by the frozen independent model; found {np.__version__}")


class VerificationError(RuntimeError):
    """Raised for changed source bytes, evidence, or replay values."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _identity(root: Path, relative: str) -> dict[str, str]:
    return {"path": relative, "sha256": _sha256((root / relative).read_bytes())}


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
    if _sha256(raw).lower() != expected_hash.lower():
        raise VerificationError(f"SHA-256 mismatch for {label}: {relative}")
    return raw


def _stable(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _close(left: Any, right: Any, tolerance: float = 1e-10) -> bool:
    return (isinstance(left, (float, int)) and not isinstance(left, bool)
            and isinstance(right, (float, int)) and not isinstance(right, bool)
            and math.isfinite(float(left)) and math.isfinite(float(right))
            and abs(float(left) - float(right)) <= tolerance * max(1.0, abs(float(left)), abs(float(right))))


def _mean(values: list[float | int]) -> float | None:
    return math.fsum(float(value) for value in values) / len(values) if values else None


def _median(values: list[float | int]) -> float | None:
    if not values:
        return None
    ordered = sorted(float(value) for value in values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2.0


def profile_frames_from_schedule(schedule: list[dict[str, Any]]) -> dict[str, str]:
    frames: dict[str, str] = {}
    for row in schedule:
        profile = row.get("profile")
        role = row.get("role")
        if not isinstance(profile, int) or isinstance(profile, bool) or role not in ("active", "off"):
            raise VerificationError("invalid role/profile in prospective schedule")
        frame = row.get("expected_frame_hex")
        key = str(profile)
        if role == "active":
            if not isinstance(frame, str) or len(frame) != 10 or any(char not in "0123456789abcdefABCDEF" for char in frame):
                raise VerificationError(f"active schedule row lacks a 5-byte profile frame: {row.get('capture_id')}")
            normalized = frame.lower()
            if key in frames and frames[key] != normalized:
                raise VerificationError(f"profile {profile} maps to multiple active frames")
            frames[key] = normalized
        elif frame is not None:
            raise VerificationError(f"source-off schedule row unexpectedly has an expected frame: {row.get('capture_id')}")
    if set(frames) != {"0", "1", "2"}:
        raise VerificationError("expected exactly profiles 0, 1 and 2 in the active schedule")
    return {key: frames[key] for key in ("0", "1", "2")}


def _validate_freeze(root: Path) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]], dict[str, Any], dict[str, str]]:
    freeze = _read_json(root / FREEZE_REL)[1]
    if (freeze.get("schema") != "sdr8266-e4-holdout-symbol-history-freeze-v1"
            or freeze.get("status") != "FROZEN_BEFORE_FINAL_REPLAY_AFTER_CROSS_PLATFORM_IDENTITY_FIX"
            or freeze.get("claim_class") != "RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY"):
        raise VerificationError("holdout history-model freeze has unexpected schema/status")
    current_analysis = [_identity(root, item) for item in ANALYSIS_REL]
    current_inputs = [_identity(root, item) for item in INPUT_REL]
    if current_analysis != freeze.get("analysis_sources"):
        raise VerificationError("frozen analysis source identities changed")
    if current_inputs != freeze.get("input_artifacts"):
        raise VerificationError("frozen input artifact identities changed")
    base_freeze = _read_json(root / BASE_FREEZE_REL)[1]
    if (base_freeze.get("schema") != "sdr8266-e4-symbol-history-freeze-v1"
            or base_freeze.get("status") != "FROZEN_BEFORE_REPLAY"):
        raise VerificationError("base one-symbol model freeze is invalid")
    base_sources = {row.get("path"): row.get("sha256") for row in base_freeze.get("analysis_sources", [])}
    if (base_sources.get(MODEL_REL) != _identity(root, MODEL_REL)["sha256"]
            or base_sources.get(PY_MODEL_REL) != _identity(root, PY_MODEL_REL)["sha256"]
            or _stable(base_freeze.get("model_specification")) != _stable(freeze.get("model_specification"))):
        raise VerificationError("reused model differs from original frozen specification")
    invocation = _read_json(root / INVOCATION_REL)[1]
    plan = _read_json(root / PLAN_REL)[1]
    adapted_manifest = _read_json(root / ADAPTED_MANIFEST_REL)[1]
    profile_frames = profile_frames_from_schedule(plan.get("schedule", []))
    if profile_frames != freeze.get("profile_frames"):
        raise VerificationError("frozen placebo profile-frame mapping changed")
    adapter = adapted_manifest.get("replay_adapter", {})
    if (adapter.get("schema") != "sdr8266-e4-source-state-reference-adapter-v1"
            or adapter.get("source_capture_manifest") != {
                "path": MANIFEST_REL, "sha256": _identity(root, MANIFEST_REL)["sha256"]}
            or adapter.get("plan") != {"path": PLAN_REL, "sha256": _identity(root, PLAN_REL)["sha256"]}
            or adapter.get("adapter_source_sha256") != _identity(root, ADAPTER_REL)["sha256"]
            or len(adapter.get("source_state_bindings", [])) != 36):
        raise VerificationError("adapted replay manifest does not bind the original rows and adapter source")
    expected_refs = invocation.get("artifacts", {})
    for key, relative in (("original_capture_manifest", MANIFEST_REL), ("plan", PLAN_REL),
                          ("templates", TEMPLATES_REL), ("node_analyzer", PROSPECTIVE_REL),
                          ("node_replay_report", BASELINE_REL)):
        if expected_refs.get(key, {}).get("sha256") != _identity(root, relative)["sha256"]:
            raise VerificationError(f"baseline invocation input mismatch for {key}")
    if expected_refs.get("node_replay_report", {}).get("path") != BASELINE_REL:
        raise VerificationError("baseline invocation points to a different replay report")
    for key, relative in (("adapted_replay_manifest", ADAPTED_MANIFEST_REL), ("adapter_source", ADAPTER_REL)):
        if (expected_refs.get(key, {}).get("path") != relative
                or expected_refs.get(key, {}).get("sha256") != _identity(root, relative)["sha256"]):
            raise VerificationError(f"baseline invocation input mismatch for {key}")
    if invocation.get("physical_operations") != "NONE" or invocation.get("serial_accessed") is not False:
        raise VerificationError("baseline replay invocation is not offline-only")
    old_result = _read_json(root / BASE_RESULT_REL)[1]
    if (old_result.get("records") is None or len(old_result["records"]) != 18
            or not isinstance(old_result.get("physical_operations"), str)
            or not old_result["physical_operations"].startswith("NONE")
            or old_result.get("hardware_accessed") is not False
            or old_result.get("radio_emission") is not False):
        raise VerificationError("historical nine-pair reference result is invalid")
    for model in ("predecessor", "successor"):
        if _stable(old_result["summary"][model]) != _stable(freeze["historical_reference"][model]):
            raise VerificationError(f"frozen historical {model} summary changed")
    previous_freeze = _read_json(root / PREVIOUS_FREEZE_REL)[1]
    previous_result = _read_json(root / PREVIOUS_RESULT_REL)[1]
    if (previous_freeze.get("schema") != "sdr8266-e4-holdout-symbol-history-freeze-v1"
            or previous_freeze.get("status") != "FROZEN_BEFORE_HOLDOUT_MODEL_REPLAY"
            or previous_result.get("schema") != "sdr8266-e4-holdout-symbol-history-v1"
            or previous_result.get("inputs", {}).get("freeze", {}).get("sha256") != _identity(root, PREVIOUS_FREEZE_REL)["sha256"]
            or freeze.get("replay_revision", {}).get("previous_freeze", {}).get("sha256") != _identity(root, PREVIOUS_FREEZE_REL)["sha256"]
            or freeze.get("replay_revision", {}).get("previous_result", {}).get("sha256") != _identity(root, PREVIOUS_RESULT_REL)["sha256"]):
        raise VerificationError("qualification-fix replay does not bind its preserved first-run freeze/result")
    return freeze, current_analysis, current_inputs, old_result, profile_frames


def _gain_summary(pairs: list[dict[str, Any]], model: str) -> dict[str, Any]:
    active = [row[f"{model}_active"] for row in pairs if isinstance(row.get(f"{model}_active"), (int, float))]
    off = [row[f"{model}_off"] for row in pairs if isinstance(row.get(f"{model}_off"), (int, float))]
    delta = [row[f"{model}_active_minus_off"] for row in pairs
             if isinstance(row.get(f"{model}_active_minus_off"), (int, float))]
    return {
        "pair_count": len(pairs),
        "active_pair_count": len(active),
        "off_pair_count": len(off),
        "paired_gain_count": len(delta),
        "active_mean_gain": _mean(active),
        "active_median_gain": _median(active),
        "active_positive_count": sum(value > 0 for value in active),
        "off_mean_gain": _mean(off),
        "off_median_gain": _median(off),
        "off_positive_count": sum(value > 0 for value in off),
        "mean_active_minus_off_gain": _mean(delta),
        "median_active_minus_off_gain": _median(delta),
        "pairs_active_gain_gt_off_gain": sum(value > 0 for value in delta),
        "undefined_gain_pairs": len(pairs) - len(delta),
    }


def _make_pairs(records: list[dict[str, Any]], expected_pair_count: int = 18) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(record["pair_id"], []).append(record)
    if len(grouped) != expected_pair_count:
        raise VerificationError(f"expected {expected_pair_count} matched pairs, found {len(grouped)}")
    pairs = []
    for pair_id, members in grouped.items():
        active = [row for row in members if row["role"] == "active"]
        off = [row for row in members if row["role"] == "off"]
        if (len(members) != 2 or len(active) != 1 or len(off) != 1
                or active[0]["block"] != off[0]["block"]
                or active[0]["profile"] != off[0]["profile"]
                or active[0]["active_first"] != off[0]["active_first"]):
            raise VerificationError(f"invalid active/off pair {pair_id}")
        pair: dict[str, Any] = {"pair_id": pair_id, "block": active[0]["block"],
                                "profile": active[0]["profile"], "active_first": active[0]["active_first"]}
        for model in ("predecessor", "successor"):
            a = active[0]["models"][model]["relative_sse_reduction"]
            o = off[0]["models"][model]["relative_sse_reduction"]
            pair[f"{model}_active"] = a
            pair[f"{model}_off"] = o
            pair[f"{model}_active_minus_off"] = a - o if isinstance(a, (int, float)) and isinstance(o, (int, float)) else None
        pairs.append(pair)
    return sorted(pairs, key=lambda row: (row["block"], row["profile"]))


def _group_summaries(pairs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
        return {"pair_count": len(rows), "predecessor": _gain_summary(rows, "predecessor"),
                "successor": _gain_summary(rows, "successor")}

    return {
        "by_profile": [{"profile": profile, **summary([row for row in pairs if row["profile"] == profile])}
                       for profile in (0, 1, 2)],
        "by_block": [{"block": block, **summary([row for row in pairs if row["block"] == block])}
                     for block in range(1, 7)],
        "by_profile_block": [
            {"profile": profile, "block": block, **summary([row for row in pairs
             if row["profile"] == profile and row["block"] == block])}
            for block in range(1, 7) for profile in (0, 1, 2)
        ],
    }


def analyze(lab_root: Path = ROOT) -> dict[str, Any]:
    root = lab_root.resolve()
    freeze, analysis_sources, input_artifacts, old_result, profile_frames = _validate_freeze(root)
    baseline_bytes, baseline = _read_json(root / BASELINE_REL)
    manifest = _read_json(root / MANIFEST_REL)[1]
    adapted_manifest = _read_json(root / ADAPTED_MANIFEST_REL)[1]
    plan = _read_json(root / PLAN_REL)[1]
    if _sha256(baseline_bytes) != _identity(root, BASELINE_REL)["sha256"]:
        raise VerificationError("baseline replay report hash changed")
    if (baseline.get("integrity_gate") != "PASS" or baseline.get("source_state_gate") != "PASS"
            or baseline.get("input_counts") != {"records": 36, "active": 18, "off": 18}
            or len(baseline.get("records", [])) != 36 or len(manifest.get("records", [])) != 36
            or len(adapted_manifest.get("records", [])) != 36
            or len(plan.get("schedule", [])) != 36):
        raise VerificationError("baseline replay or frozen schedule is incomplete")
    manifest_by_id = {row.get("capture_id"): row for row in manifest["records"]}
    adapted_by_id = {row.get("capture_id"): row for row in adapted_manifest["records"]}
    if len(manifest_by_id) != 36 or len(adapted_by_id) != 36:
        raise VerificationError("duplicate capture IDs in finalized manifest")
    rows = []
    for sequence, planned in enumerate(plan["schedule"]):
        result = baseline["records"][sequence]
        captured = manifest_by_id.get(planned["capture_id"])
        adapted = adapted_by_id.get(planned["capture_id"])
        if captured is None or adapted is None or not result.get("fit_complete") or not result.get("header_fit"):
            raise VerificationError(f"missing complete replay row {planned['capture_id']}")
        for key in ("capture_id", "sequence", "block", "profile", "role", "pair_id", "active_first", "expected_frame_hex"):
            if result.get(key) != planned.get(key) or captured.get(key) != planned.get(key) or adapted.get(key) != planned.get(key):
                raise VerificationError(f"schedule/replay/manifest mismatch for {planned['capture_id']} field {key}")
        for ref_name in ("raw", "metadata", "sidecar", "source_state", "binding"):
            original_ref = captured.get(ref_name, {})
            adapted_ref = adapted.get(ref_name, {})
            if any(original_ref.get(key) != adapted_ref.get(key) for key in ("path", "sha256")):
                raise VerificationError(f"adapted/original {ref_name} binding mismatch for {planned['capture_id']}")
        state_ref = adapted["source_state"]
        expected_phase = "post_active" if planned["role"] == "active" else "off_capture"
        if state_ref.get("device_alias") != "Board B" or state_ref.get("phase") != expected_phase:
            raise VerificationError(f"adapted source-state reference has wrong phase/device for {planned['capture_id']}")
        raw_ref = captured.get("raw", {})
        if result.get("raw_path") != raw_ref.get("path") or result.get("raw_sha256", "").lower() != raw_ref.get("sha256", "").lower():
            raise VerificationError(f"replay/raw binding mismatch for {planned['capture_id']}")
        # Re-hash all capture-level inputs already validated semantically by the pinned replay.
        for ref_name in ("raw", "metadata", "sidecar", "source_state", "binding"):
            ref = adapted.get(ref_name)
            if not isinstance(ref, dict):
                raise VerificationError(f"missing {ref_name} reference for {planned['capture_id']}")
            data = _safe_read(root, ref.get("path", ""), ref.get("sha256", ""), f"{ref_name} {planned['capture_id']}")
            if ref_name == "raw":
                if len(data) != 4096:
                    raise VerificationError(f"E4 byte count mismatch for {planned['capture_id']}")
                samples = [item[0] for item in struct.iter_unpack("<I", data)]
                if len(samples) != 1024:
                    raise VerificationError(f"E4 word count mismatch for {planned['capture_id']}")
            elif ref_name == "sidecar":
                capture = json.loads(data.decode("utf-8"))
                e4 = capture.get("e4_series", {})
                if (e4.get("raw_sha256", "").lower() != raw_ref.get("sha256", "").lower()
                        or e4.get("sample_count") != 1024 or capture.get("device_alias") != "Board A"):
                    raise VerificationError(f"capture sidecar/E4 identity mismatch for {planned['capture_id']}")
            elif ref_name == "source_state":
                source_state = json.loads(data.decode("utf-8"))
                if (source_state.get("capture_id") != planned["capture_id"]
                        or source_state.get("role") != planned["role"]
                        or source_state.get("sequence") != planned["sequence"]
                        or source_state.get("phase") != expected_phase
                        or source_state.get("device_alias") != state_ref.get("device_alias")):
                    raise VerificationError(f"source-state receipt/reference mismatch for {planned['capture_id']}")
        if result.get("sample_count") != 1024 or not isinstance(result.get("header_fit"), dict):
            raise VerificationError(f"baseline fit/count mismatch for {planned['capture_id']}")
        model_frame_hex = profile_frames[str(result["profile"])]
        expected_frame = result.get("expected_frame_hex")
        if result["role"] == "active" and (not isinstance(expected_frame, str) or expected_frame.lower() != model_frame_hex):
            raise VerificationError(f"active row frame differs from frozen profile assignment: {planned['capture_id']}")
        bits = BASE_MODEL.frame_bits(model_frame_hex)
        levels = BASE_MODEL.aperture_levels(samples, result["header_fit"])
        model = BASE_MODEL.model_output(levels, bits)
        rows.append({
            "capture_id": result["capture_id"], "pair_id": result["pair_id"],
            "block": result["block"], "profile": result["profile"], "role": result["role"],
            "active_first": result["active_first"], "expected_frame_hex": result["expected_frame_hex"],
            "analysis_frame_hex": model_frame_hex,
            "raw_path": result["raw_path"], "raw_sha256": result["raw_sha256"],
            "sample_count": result["sample_count"], "header_fit": result["header_fit"],
            "baseline_exact_frame_and_crc": result["exact_expected_frame_and_crc"],
            "baseline_header_score": result["header_fit"]["score"],
            "baseline_header_errors": result["header_fit"]["header_errors"],
            "models": {
                "predecessor": {"relative_sse_reduction": model["predecessor_relative_sse_reduction"],
                    "m0_tail_sse": model["m0_predecessor_eval_sse"], "m1_tail_sse": model["m1_predecessor_eval_sse"],
                    "coefficients": model["predecessor_coefficients"], "evaluation_symbols": model["predecessor_eval_symbols"]},
                "successor": {"relative_sse_reduction": model["successor_relative_sse_reduction"],
                    "m0_tail_sse": model["m0_successor_eval_sse"], "m1_tail_sse": model["m1_successor_eval_sse"],
                    "coefficients": model["successor_coefficients"], "evaluation_symbols": model["successor_eval_symbols"]},
            },
        })
    if len(rows) != 36 or sum(row["role"] == "active" for row in rows) != 18 or sum(row["role"] == "off" for row in rows) != 18:
        raise VerificationError("expected 18 active and 18 source-off rows")
    pairs = _make_pairs(rows)
    summary = {
        "record_count": 36, "pair_count": 18, "active_records": 18, "matched_off_records": 18,
        "predecessor": _gain_summary(pairs, "predecessor"),
        "successor": _gain_summary(pairs, "successor"),
    }
    return {
        "schema": "sdr8266-e4-holdout-symbol-history-v1",
        "claim_class": "RETROSPECTIVE_OUT_OF_COHORT_DESCRIPTIVE_ONLY",
        "physical_operations": "NONE", "hardware_accessed": False,
        "serial_accessed": False, "radio_emission": False,
        "source_state_gate": "PASS", "acquisition_integrity_gate": "PASS",
        "baseline_frame_recovery": baseline["exact_frame_recovery"],
        "inputs": {
            "freeze": _identity(root, FREEZE_REL), "analysis_sources": analysis_sources,
            "input_artifacts": input_artifacts,
            "capture_manifest_bridge": {
                "original": {"path": MANIFEST_REL,
                    "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == MANIFEST_REL)},
                "adapted": {"path": ADAPTED_MANIFEST_REL,
                    "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == ADAPTED_MANIFEST_REL)},
                "adapter_source": {"path": ADAPTER_REL,
                    "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == ADAPTER_REL)},
            },
            "previous_run": {
                "freeze": {"path": PREVIOUS_FREEZE_REL,
                    "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == PREVIOUS_FREEZE_REL)},
                "result": {"path": PREVIOUS_RESULT_REL,
                    "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == PREVIOUS_RESULT_REL)},
            },
            "source_model_specification": _read_json(root / BASE_FREEZE_REL)[1]["model_specification"],
            "historical_reference": {
                "path": BASE_RESULT_REL,
                "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == BASE_RESULT_REL),
                "cohort": "randomized_matrix, 3 blocks x 3 profiles, 9 active/off pairs",
                "summary": old_result["summary"],
            },
            "prospective_baseline_replay": {
                "path": BASELINE_REL,
                "sha256": next(row["sha256"] for row in input_artifacts if row["path"] == BASELINE_REL),
                "uniform_index_recomputed_byte_inputs": "PASS",
            },
        },
        "method": {
            "model": "unchanged static/predecessor/successor one-symbol model from e4_symbol_history_model.mjs",
            "fit": "reuse existing 61-period +/-3% uniform-index known-header-only receiver fit for each row; no fit changes",
            "training_indices": "k=1..14 for every model",
            "predecessor_evaluation_indices": "k=16..39",
            "successor_evaluation_indices": "k=16..38",
            "metric": "G = 1 - SSE(M1)/SSE(M0); undefined when M0 SSE <= 1e-18 raw-units-squared",
            "summaries": "all rows and matched pairs; descriptive means/medians/counts overall, by profile, block, and profile-by-block",
            "inference": "no pooling across cohorts, p-values, confidence intervals, or new scientific gate",
            "source_off_assignment": "each source-off row is scored against its paired active row profile frame as a placebo label; it has no expected transmitted frame",
        },
        "interpretation_limits": [
            "this is retrospective because the holdout recovery and shape results are already known",
            "an active-minus-off prediction difference is a sample-index-domain association and does not identify RF or estimator memory",
            "receiver state, residual timing and aperture phase remain competing explanations",
            "best-header fitting on source-off rows may select structured noise and is not an unbiased null",
            "E4 cadence remains derived; no RF sample-rate, register-scale, or coherent-I/Q interpretation follows",
            "the established fixture geometry is 31 cm antenna-centre spacing and 29 cm PCB-edge gap; this analysis makes no geometry or cable claim",
        ],
        "summary": summary,
        **_group_summaries(pairs),
        "pairs": pairs,
        "records": sorted(rows, key=lambda row: (row["block"], row["profile"], 0 if row["role"] == "active" else 1)),
    }


def compare(actual: Any, expected: Any, location: str = "$", stats: dict[str, Any] | None = None) -> dict[str, Any]:
    if stats is None:
        stats = {"numeric_fields": 0, "maximum_absolute_difference": 0.0, "maximum_relative_difference": 0.0}
    if isinstance(expected, bool) or expected is None or isinstance(expected, str):
        if actual != expected:
            raise VerificationError(f"value mismatch at {location}: {actual!r} != {expected!r}")
        return stats
    if isinstance(expected, (int, float)):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool) or not math.isfinite(float(actual)):
            raise VerificationError(f"numeric field missing at {location}")
        difference = abs(float(actual) - float(expected))
        if difference > max(1e-6, 2e-8 * max(1.0, abs(float(expected)))):
            raise VerificationError(f"numeric mismatch at {location}: {actual!r} != {expected!r}")
        stats["numeric_fields"] += 1
        stats["maximum_absolute_difference"] = max(stats["maximum_absolute_difference"], difference)
        stats["maximum_relative_difference"] = max(stats["maximum_relative_difference"], difference / max(abs(float(expected)), 1e-12))
        return stats
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            raise VerificationError(f"list mismatch at {location}")
        for index, (left, right) in enumerate(zip(actual, expected)):
            compare(left, right, f"{location}[{index}]", stats)
        return stats
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise VerificationError(f"object-key mismatch at {location}")
        for key, value in expected.items():
            compare(actual[key], value, f"{location}.{key}", stats)
        return stats
    raise VerificationError(f"unsupported value at {location}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-report", type=Path, required=True)
    parser.add_argument("--lab-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = analyze(args.lab_root)
    expected = json.loads(args.node_report.read_text(encoding="utf-8"))
    stats = compare(report, expected)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    print(json.dumps({"status": "PASS", "independent_replay": "PASS", **stats,
                      "tolerance": {"relative": 2e-8, "absolute": 1e-6},
                      "summary": report["summary"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
