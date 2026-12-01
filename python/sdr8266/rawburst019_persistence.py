"""Strict offline, segment-level persistence summaries for RAW32 0.1.9 runs."""

from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import numpy as np

from .rawburst_replay import read_raw32


ROOT = Path(__file__).resolve().parents[2]
PLAN_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-preregistration/1"
RUN_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-run-order/1"
ANALYSIS_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-analysis/1"
PERSISTENCE_SCHEMA = "sdr8266-rawburst019-acqdiag-v2-persistence-analysis/1"
SAMPLE_COUNT = 2048
CAPTURE_COUNT = 8
SEGMENT_COUNT = 4
SAMPLES_PER_SEGMENT = SAMPLE_COUNT // SEGMENT_COUNT
SCHEDULE_FIELDS = (
    "sequence", "pair_id", "pair_order", "receiver_alias", "source_mode",
    "replicate", "channel", "sample_count", "prefill",
    "receiver_pll_offset_units", "source_pll_offset_units",
)


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not accepted: {value}")


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"non-finite JSON number is not accepted: {value}")
    return result


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON object key is not accepted: {key}")
        value[key] = item
    return value


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _inside_root(path: Path, *, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must stay inside the repository: {path}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved


def _repo_path(value: Any, *, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be a repository-relative path")
    win = PureWindowsPath(value)
    posix = PurePosixPath(value.replace("\\", "/"))
    if win.is_absolute() or win.drive or posix.is_absolute() or ".." in posix.parts:
        raise ValueError(f"{label} must stay repository-relative: {value}")
    return _inside_root(ROOT.joinpath(*posix.parts), label=label)


def _run_path(value: Any, *, run_dir: Path, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} must be a nonempty run-relative path")
    win = PureWindowsPath(value)
    posix = PurePosixPath(value.replace("\\", "/"))
    if (win.is_absolute() or win.drive or posix.is_absolute() or
            ".." in posix.parts or not posix.parts):
        raise ValueError(f"{label} must stay within the run directory: {value}")
    base = run_dir.resolve()
    resolved = base.joinpath(*posix.parts).resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory: {value}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is missing: {resolved}")
    return resolved


def _read_json(path: Path, *, label: str) -> dict[str, Any]:
    value = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=_reject_constant,
        parse_float=_finite_float,
        object_pairs_hook=_unique_object,
    )
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object")
    return value


def _equal(observed: Any, expected: Any, label: str) -> None:
    if observed != expected:
        raise ValueError(f"{label} differs: observed={observed!r}, expected={expected!r}")


def _signed10(values: np.ndarray) -> np.ndarray:
    codes = np.asarray(values, dtype=np.int32) & 0x3FF
    return np.where(codes >= 512, codes - 1024, codes).astype(np.int16)


def segment_persistence(payload: bytes) -> dict[str, Any]:
    """Summarize four fixed windows using only signed lower-20 RAW32 fields."""
    if len(payload) != SAMPLE_COUNT * 4:
        raise ValueError(f"persistence analysis requires exactly {SAMPLE_COUNT * 4} RAW32 bytes")
    words = np.frombuffer(payload, dtype="<u4")
    a_codes = _signed10(words & np.uint32(0x3FF))
    b_codes = _signed10((words >> np.uint32(10)) & np.uint32(0x3FF))
    all_segments: list[dict[str, Any]] = []
    for segment_index in range(SEGMENT_COUNT):
        start = segment_index * SAMPLES_PER_SEGMENT
        stop = start + SAMPLES_PER_SEGMENT
        a = a_codes[start:stop]
        b = b_codes[start:stop]
        i = a.astype(np.float64) / 512.0
        q = -b.astype(np.float64) / 512.0
        centered_i = i - np.mean(i)
        centered_q = q - np.mean(q)
        rms = float(np.sqrt(np.mean(centered_i * centered_i + centered_q * centered_q)))

        def component_summary(codes: np.ndarray) -> dict[str, Any]:
            return {
                "distinct_signed_code_count": int(np.unique(codes).size),
                "transition_count": int(np.count_nonzero(np.diff(codes))),
                "constant_within_segment": bool(np.all(codes == codes[0])),
            }

        component_codes = {"A": component_summary(a), "B": component_summary(b)}
        all_segments.append({
            "segment_index": segment_index + 1,
            "sample_start_inclusive": start,
            "sample_stop_exclusive": stop,
            "sample_count": SAMPLES_PER_SEGMENT,
            "mean_removed_complex_rms_normalized_code_units": rms,
            "component_codes": component_codes,
            "lower20_constant": all(
                component_codes[key]["constant_within_segment"] for key in ("A", "B")),
        })

    constant_segments = sum(row["lower20_constant"] for row in all_segments)
    if constant_segments == SEGMENT_COUNT:
        disposition = "constant-lower20-across-all-segments"
    elif constant_segments:
        disposition = "constant-lower20-in-some-segments"
    else:
        disposition = "varying-lower20-throughout-segments"
    return {
        "sample_count": SAMPLE_COUNT,
        "segment_count": SEGMENT_COUNT,
        "samples_per_segment": SAMPLES_PER_SEGMENT,
        "constant_segment_count": int(constant_segments),
        "lower20_persistence_description": disposition,
        "full_capture_lower20_constant": constant_segments == SEGMENT_COUNT,
        "segments": all_segments,
    }


def analyze(preregistration_path: Path, run_order_path: Path) -> dict[str, Any]:
    """Create a separately bound persistence report without changing v2 analysis."""
    plan_path = _inside_root(preregistration_path, label="preregistration")
    run_path = _inside_root(run_order_path, label="run order")
    plan = _read_json(plan_path, label="preregistration")
    run = _read_json(run_path, label="run order")
    plan_hash = sha256_file(plan_path)
    run_hash = sha256_file(run_path)

    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("persistence replay requires the frozen v2 NOT-RUN preregistration")
    outputs = plan.get("outputs", {})
    expected_plan = _repo_path(outputs.get("preregistration"), label="planned preregistration")
    expected_run = _repo_path(outputs.get("run_order"), label="planned run order")
    _equal(plan_path, expected_plan, "preregistration path")
    _equal(run_path, expected_run, "run-order path")
    if (run.get("schema") != RUN_SCHEMA or run.get("result") != "PASS" or
            run.get("failure") is not None or
            run.get("preregistration_sha256") != plan_hash or
            run.get("completed_sequence_count") != CAPTURE_COUNT or
            run.get("all_devices_radio_off_verified") is not True):
        raise ValueError("run order is incomplete or not bound to the frozen plan/off state")
    schedule = plan.get("schedule")
    rows = run.get("captures")
    if (not isinstance(schedule, list) or len(schedule) != CAPTURE_COUNT or
            run.get("expected_schedule") != schedule or
            not isinstance(rows, list) or len(rows) != len(schedule)):
        raise ValueError("plan/run schedule must contain the same eight captures")
    if any(row.get("sample_count") != SAMPLE_COUNT for row in schedule):
        raise ValueError("frozen v2 schedule must use 2,048 samples per capture")

    analysis_path = _repo_path(outputs.get("analysis"), label="planned primary analysis")
    primary = _read_json(analysis_path, label="primary analysis")
    primary_hash = sha256_file(analysis_path)
    if (primary.get("schema") != ANALYSIS_SCHEMA or
            primary.get("analysis_result") != "PASS" or
            primary.get("preregistration_sha256") != plan_hash or
            primary.get("run_order_sha256") != run_hash or
            primary.get("scientific_disposition") not in {"PASS", "FAIL", "INCONCLUSIVE"}):
        raise ValueError("primary analysis is missing or not bound to the frozen v2 inputs")

    run_dir = run_path.parent
    analyzed: list[dict[str, Any]] = []
    for index, (scheduled, row) in enumerate(zip(schedule, rows), start=1):
        if not isinstance(scheduled, dict) or not isinstance(row, dict):
            raise ValueError(f"capture {index} schedule and run entries must be objects")
        for field in SCHEDULE_FIELDS:
            _equal(row.get(field), scheduled.get(field), f"capture {index} {field}")
        _equal(row.get("sequence"), index, f"capture {index} run-order sequence")
        _equal(row.get("result"), "PASS", f"capture {index} run result")

        payload_path = _run_path(row.get("payload_file"), run_dir=run_dir,
                                 label=f"capture {index} payload")
        sidecar_path = _run_path(row.get("capture_receipt_file"), run_dir=run_dir,
                                 label=f"capture {index} sidecar")
        expected_sidecar_path = Path(f"{payload_path}.capture.json").resolve()
        _equal(sidecar_path, expected_sidecar_path, f"capture {index} adjacent sidecar path")
        payload_hash = sha256_file(payload_path)
        sidecar_hash = sha256_file(sidecar_path)
        _equal(row.get("payload_sha256", "").upper(), payload_hash,
               f"capture {index} payload SHA-256")
        _equal(row.get("capture_receipt_sha256", "").upper(), sidecar_hash,
               f"capture {index} sidecar SHA-256")
        sidecar = _read_json(sidecar_path, label=f"capture {index} sidecar")
        _equal(row.get("capture_result"), sidecar, f"capture {index} embedded sidecar")
        _equal(sidecar.get("payload_file"), payload_path.name,
               f"capture {index} sidecar payload reference")
        _equal(sidecar.get("receipt_file"), sidecar_path.name,
               f"capture {index} sidecar receipt reference")
        expected_source_off = scheduled.get("source_mode") == "source-off"
        _equal(sidecar.get("source_off_control"), expected_source_off,
               f"capture {index} source state")

        iq, replay = read_raw32(payload_path)
        _equal(replay.get("source_capture_receipt"), sidecar,
               f"capture {index} strict replay sidecar")
        _equal(int(iq.size), SAMPLE_COUNT, f"capture {index} strict replay sample count")
        detail = segment_persistence(payload_path.read_bytes())
        analyzed.append({
            "sequence": scheduled["sequence"],
            "pair_id": scheduled["pair_id"],
            "receiver_alias": scheduled["receiver_alias"],
            "source_mode": scheduled["source_mode"],
            "payload_file": payload_path.name,
            "payload_sha256": payload_hash,
            "sidecar_file": sidecar_path.name,
            "sidecar_sha256": sidecar_hash,
            "protocol_sequence": sidecar.get("capture_sequence"),
            "segment_summary": detail,
        })

    pair_groups: list[dict[str, Any]] = []
    for pair_id in dict.fromkeys(row["pair_id"] for row in schedule):
        pair_rows = [row for row in analyzed if row["pair_id"] == pair_id]
        receiver_aliases = {row["receiver_alias"] for row in pair_rows}
        modes = {row["source_mode"] for row in pair_rows}
        if len(pair_rows) != 2 or len(receiver_aliases) != 1 or modes != {
                "bounded-active", "source-off"}:
            raise ValueError(f"pair {pair_id} must retain one active and one source-off row")
        pair_groups.append({
            "pair_id": pair_id,
            "receiver_alias": pair_rows[0]["receiver_alias"],
            "captures_by_source_mode": {
                row["source_mode"]: row["sequence"] for row in pair_rows},
        })

    return {
        "schema": PERSISTENCE_SCHEMA,
        "result": "PASS",
        "analysis_completion_result": "PASS",
        "scientific_disposition": primary["scientific_disposition"],
        "experiment_scientific_disposition": primary["scientific_disposition"],
        "claim_class": "DERIVED-DESCRIPTIVE-RAW32-CODE-PERSISTENCE",
        "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
        "preregistration_sha256": plan_hash,
        "run_order_file": run_path.relative_to(ROOT).as_posix(),
        "run_order_sha256": run_hash,
        "primary_analysis_file": analysis_path.relative_to(ROOT).as_posix(),
        "primary_analysis_sha256": primary_hash,
        "primary_analysis_result": primary["analysis_result"],
        "capture_count": len(analyzed),
        "segment_policy": {
            "segment_count": SEGMENT_COUNT,
            "samples_per_segment": SAMPLES_PER_SEGMENT,
            "partition": "four contiguous equal windows in capture order; no overlap",
            "components": "signed 10-bit A from word bits 0..9; signed 10-bit B from bits 10..19",
            "complex_convention": "I=A/512, Q=-B/512",
            "thresholds_applied": False,
            "pooled_across_receivers_or_pairs": False,
        },
        "captures": analyzed,
        "pair_groups": pair_groups,
        "interpretation_boundary": (
            "Strictly replay-validated finite lower-20 code persistence summaries only. "
            "Segment variation or constancy does not establish RF presence/absence, "
            "source attribution, clipping, calibrated amplitude/sample rate, or generic "
            "complex-I/Q semantics. This derived receipt does not change the registered "
            "primary scientific disposition."
        ),
    }


def write_report(report: dict[str, Any], output_path: Path) -> Path:
    """Write a new persistence artifact inside the run directory only once."""
    output = output_path.resolve()
    try:
        output.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("persistence output must stay inside the repository") from exc
    if output.name != "persistence-analysis.json":
        raise ValueError("persistence output filename must be persistence-analysis.json")
    run_reference = _repo_path(report.get("run_order_file"), label="report run order")
    if output.parent.resolve() != run_reference.parent.resolve():
        raise ValueError("persistence output must sit beside the bound run order")
    if not output.parent.is_dir():
        raise FileNotFoundError(f"persistence run directory is missing: {output.parent}")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite persistence result: {output}")
    output.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8", newline="\n")
    return output
