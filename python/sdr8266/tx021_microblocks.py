"""Integrity-bound descriptive microblock analysis of TX021 RAW32 captures.

This module rechecks the TX021 plan/run/capture lineage and computes signed-10
code-domain q in fixed, contiguous, non-overlapping windows.  Windows remain
nested observations within their scheduled capture; no window is treated as an
independent trial and no detector threshold is used.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import struct
import zlib
from pathlib import Path, PurePosixPath
from typing import Any


CONDITIONS = ("source-off", "arm-only", "bounded-active")
WINDOW_SIZES = (32, 64, 128, 256)
SAMPLE_COUNT = 2048
EXPECTED_CAPTURE_COUNT = 18
SCHEDULE_FIELDS = (
    "sequence", "block", "permutation", "position_in_block",
    "condition_position_in_receiver_block", "receiver_order_position",
    "receiver_alias", "receiver_identity_sha256", "condition", "prefill",
    "nonce", "payload", "channel", "sample_count",
    "sample_rate_hz_user_supplied", "source_alias", "source_identity_sha256",
)
RAW32_ENCODING = "raw32-le-u32"
RAW32_NORMALIZATION = (
    "dimensionless signed 10-bit A/B codes from low 20 word bits; upper 12 bits are opaque"
)
RAW32_CONVENTION = "I=A/512, Q=-B/512"
RAW32_CRC_ALGORITHM = "CRC-32/ISO-HDLC over all four little-endian bytes per sample word"


def _json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _path_sha256(path: Path, label: str) -> str:
    try:
        return _sha256(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"cannot read {label}: {exc}") from exc


def _repo_file(root: Path, reference: str, label: str) -> Path:
    if not isinstance(reference, str) or not reference.strip():
        raise ValueError(f"{label} path is missing")
    candidate = Path(reference)
    if not candidate.is_absolute():
        candidate = root / Path(*PurePosixPath(reference.replace("\\", "/")).parts)
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} path escapes the repository root") from exc
    if not resolved.is_file():
        raise ValueError(f"{label} file does not exist: {reference}")
    return resolved


def _repo_rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError("input path is outside the repository root") from exc


def _schedule_row_sha256(row: dict[str, Any]) -> str:
    row_subset = {key: row[key] for key in SCHEDULE_FIELDS if key in row}
    return _sha256(json.dumps(
        row_subset, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8"))


def _schedule_rows(plan: dict[str, Any]) -> list[dict[str, Any]]:
    schedule = plan.get("schedule")
    if isinstance(schedule, dict):
        schedule = schedule.get("rows", schedule.get("sequence"))
    if (not isinstance(schedule, list) or len(schedule) != EXPECTED_CAPTURE_COUNT
            or not all(isinstance(row, dict) for row in schedule)):
        raise ValueError("frozen TX021 plan must contain exactly 18 schedule rows")
    return schedule


def _finite_summary(values: list[float]) -> dict[str, float]:
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError("summary values must be a nonempty finite sequence")
    return {
        "minimum": min(values),
        "maximum": max(values),
        "median": float(statistics.median(values)),
    }


def signed10_sample_square_sums(payload: bytes, sample_count: int) -> tuple[int, ...]:
    """Return A²+B² per RAW32 word; ignore opaque upper 12 bits."""
    if not isinstance(payload, bytes):
        raise TypeError("RAW32 payload must be bytes")
    if (not isinstance(sample_count, int) or isinstance(sample_count, bool)
            or sample_count <= 0):
        raise ValueError("sample_count must be a positive integer")
    if len(payload) != sample_count * 4:
        raise ValueError("RAW32 byte length must equal four bytes per sample")

    sums: list[int] = []
    for (word,) in struct.iter_unpack("<I", payload):
        a = word & 0x3FF
        b = (word >> 10) & 0x3FF
        if a & 0x200:
            a -= 0x400
        if b & 0x200:
            b -= 0x400
        sums.append(a * a + b * b)
    return tuple(sums)


def q_from_square_sums(square_sums: tuple[int, ...] | list[int]) -> float:
    """Compute q = sqrt(mean((A/512)^2 + (B/512)^2)) for one window."""
    if not square_sums:
        raise ValueError("q requires at least one signed-10 sample")
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0
           for value in square_sums):
        raise ValueError("sample square sums must be nonnegative integers")
    return math.sqrt(math.fsum(square_sums) / len(square_sums)) / 512.0


def _window_records(square_sums: tuple[int, ...], window_size: int) -> dict[str, Any]:
    if window_size not in WINDOW_SIZES:
        raise ValueError("window_size must be one of 32, 64, 128 or 256 samples")
    if len(square_sums) != SAMPLE_COUNT:
        raise ValueError("TX021 microblock input must contain exactly 2,048 samples")

    q_values: list[float] = []
    for start in range(0, SAMPLE_COUNT, window_size):
        q_values.append(q_from_square_sums(
            square_sums[start:start + window_size]
        ))
    return {
        "window_size_samples": window_size,
        "window_count": len(q_values),
        "window_q_rms_signed10": q_values,
        "within_capture_window_q": {
            "mean": float(statistics.fmean(q_values)),
            "median": float(statistics.median(q_values)),
            "minimum": min(q_values),
            "maximum": max(q_values),
            "population_standard_deviation": float(statistics.pstdev(q_values)),
        },
    }


def _verify_capture_link(root: Path, plan: dict[str, Any], plan_sha: str,
                         schedule_row: dict[str, Any], run_row: dict[str, Any]
                         ) -> dict[str, Any]:
    expected_hash = _schedule_row_sha256(schedule_row)
    if run_row.get("planned_schedule_row_sha256") != expected_hash:
        raise ValueError("run-order schedule-row hash differs from the frozen plan")

    compare_fields = (
        "sequence", "block", "permutation", "position_in_block",
        "condition_position_in_receiver_block", "receiver_order_position",
        "receiver_alias", "receiver_identity_sha256", "condition", "prefill",
        "nonce", "channel", "sample_count", "sample_rate_hz_user_supplied",
        "source_alias", "source_identity_sha256",
    )
    for key in compare_fields:
        if (key in schedule_row and key in run_row
                and run_row.get(key) != schedule_row[key]):
            raise ValueError(f"run-order {key} differs from the frozen plan row")
    if run_row.get("result") != "PASS":
        raise ValueError("every TX021 run-order row must report PASS")

    outputs = plan["outputs"]
    run_root = outputs["root"].rstrip("/")
    expected_payload = f"{run_root}/{schedule_row['payload']}"
    expected_sidecar = f"{expected_payload}.capture.json"
    if (run_row.get("payload") != expected_payload
            or run_row.get("capture_sidecar") != expected_sidecar):
        raise ValueError("run-order payload or sidecar path differs from the frozen plan")

    payload_path = _repo_file(root, expected_payload, "RAW32 payload")
    sidecar_path = _repo_file(root, expected_sidecar, "RAW32 sidecar")
    payload = payload_path.read_bytes()
    sidecar_bytes = sidecar_path.read_bytes()
    payload_sha = _sha256(payload)
    sidecar_sha = _sha256(sidecar_bytes)
    if len(payload) != SAMPLE_COUNT * 4:
        raise ValueError("TX021 RAW32 payload must contain exactly 2,048 words")
    if run_row.get("payload_sha256", "").upper() != payload_sha:
        raise ValueError("run-order payload SHA-256 does not match bytes")
    if run_row.get("capture_sidecar_sha256", "").upper() != sidecar_sha:
        raise ValueError("run-order sidecar SHA-256 does not match bytes")

    sidecar = json.loads(sidecar_bytes.decode("utf-8"))
    if not isinstance(sidecar, dict):
        raise ValueError("capture sidecar must be a JSON object")
    crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    expected_sidecar_fields = {
        "result": "PASS",
        "tx021_condition": schedule_row["condition"],
        "sample_count": SAMPLE_COUNT,
        "received_sample_count": SAMPLE_COUNT,
        "payload_bytes": SAMPLE_COUNT * 4,
        "encoding": RAW32_ENCODING,
        "normalization": RAW32_NORMALIZATION,
        "complex_convention": RAW32_CONVENTION,
        "payload_crc32_algorithm": RAW32_CRC_ALGORITHM,
        "payload_crc32_actual": crc,
        "payload_crc32_expected": crc,
        "payload_sha256": payload_sha,
        "radio_state_after_capture": "off",
        "overall_condition_result": "PASS",
        "channel": schedule_row["channel"],
        "sample_rate_hz_user_supplied": schedule_row["sample_rate_hz_user_supplied"],
        "source_port_usb_identity_sha256": schedule_row["source_identity_sha256"],
        "capture_port_usb_identity_sha256": schedule_row["receiver_identity_sha256"],
    }
    for key, expected in expected_sidecar_fields.items():
        actual = sidecar.get(key)
        if key in {"payload_crc32_actual", "payload_crc32_expected"} and isinstance(actual, str):
            actual = actual.upper()
        if actual != expected:
            raise ValueError(f"capture sidecar {key} does not match validated RAW32 evidence")

    device = sidecar.get("device")
    if not isinstance(device, dict) or device.get("version") != "0.1.9":
        raise ValueError("TX021 RAW32 sidecar does not identify receiver firmware 0.1.9")
    checks = sidecar.get("capture_end_checks")
    if (not isinstance(checks, dict) or checks.get("changed") != SAMPLE_COUNT
            or checks.get("outside") != 0 or checks.get("guard") != 0
            or checks.get("radio_off") != 1):
        raise ValueError("TX021 capture end checks are incomplete")
    gates = sidecar.get("capture_integrity_gates")
    required_integrity_gates = (
        "firmware_success_path", "crc32_match", "exact_sample_count",
        "outside_buffer_zero", "guard_zero",
        "target_unwritten_and_overrun_error_gates_passed", "radio_off",
    )
    if (not isinstance(gates, dict)
            or any(gates.get(key) is not True for key in required_integrity_gates)):
        raise ValueError("TX021 capture sidecar integrity gates are incomplete")

    binding = sidecar.get("campaign_row_binding")
    binding_expectations = {
        "schema": "sdr8266-tx021-capture-row-binding/1",
        "preregistration_sha256": plan_sha,
        "global_sequence": schedule_row["sequence"],
        "block": schedule_row["block"],
        "permutation": schedule_row["permutation"],
        "position_in_block": schedule_row["position_in_block"],
        "receiver_order_position": schedule_row["receiver_order_position"],
        "receiver_alias": schedule_row["receiver_alias"],
        "receiver_identity_sha256": schedule_row["receiver_identity_sha256"],
        "source_identity_sha256": schedule_row["source_identity_sha256"],
        "condition": schedule_row["condition"],
        "prefill": schedule_row["prefill"],
        "planned_host_nonce": schedule_row["nonce"],
        "payload_path": expected_payload,
        "payload_sha256": payload_sha,
        "planned_schedule_row_sha256": expected_hash,
        "firmware_sequence_is_separate_from_global_sequence": True,
    }
    if not isinstance(binding, dict):
        raise ValueError("TX021 capture sidecar lacks its campaign row binding")
    for key, expected in binding_expectations.items():
        if binding.get(key) != expected:
            raise ValueError(f"capture sidecar row binding {key} differs from frozen evidence")

    protocol = sidecar.get("raw32_prepare_go")
    ready = protocol.get("ready") if isinstance(protocol, dict) else None
    if (not isinstance(ready, dict) or ready.get("result") != "READY"
            or ready.get("sample_count") != SAMPLE_COUNT
            or ready.get("sequence") != sidecar.get("capture_sequence")
            or ready.get("nonce") != schedule_row["nonce"]
            or ready.get("prefill") != schedule_row["prefill"]
            or sidecar.get("capture_sequence") != binding.get("firmware_capture_sequence")):
        raise ValueError("TX021 READY/GO sidecar fields do not match the scheduled capture")

    square_sums = signed10_sample_square_sums(payload, SAMPLE_COUNT)
    return {
        "sequence": schedule_row["sequence"],
        "block": schedule_row["block"],
        "condition": schedule_row["condition"],
        "payload_path": expected_payload,
        "payload_sha256": payload_sha,
        "sidecar_path": expected_sidecar,
        "sidecar_sha256": sidecar_sha,
        "full_record_q_rms_signed10": q_from_square_sums(square_sums),
        "square_sums": square_sums,
    }


def _condition_summaries(captures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for window_size in WINDOW_SIZES:
        for condition in CONDITIONS:
            selected = [capture for capture in captures if capture["condition"] == condition]
            capture_summaries: list[dict[str, Any]] = []
            for capture in selected:
                item = next(
                    row for row in capture["window_summaries"]
                    if row["window_size_samples"] == window_size
                )
                stats = item["within_capture_window_q"]
                capture_summaries.append({
                    "sequence": capture["sequence"],
                    "block": capture["block"],
                    "window_q_mean": stats["mean"],
                    "window_q_median": stats["median"],
                    "window_q_minimum": stats["minimum"],
                    "window_q_maximum": stats["maximum"],
                    "window_q_population_standard_deviation": (
                        stats["population_standard_deviation"]
                    ),
                })
            if len(capture_summaries) != 6:
                raise ValueError(f"condition {condition} must have six scheduled captures")
            median_values = [row["window_q_median"] for row in capture_summaries]
            mean_values = [row["window_q_mean"] for row in capture_summaries]
            span_values = [row["window_q_maximum"] - row["window_q_minimum"]
                           for row in capture_summaries]
            within_capture_sd = [row["window_q_population_standard_deviation"]
                                 for row in capture_summaries]
            results.append({
                "window_size_samples": window_size,
                "condition": condition,
                "capture_count": len(capture_summaries),
                "summary_unit": "one complete scheduled capture; windows remain nested",
                "capture_level_window_median_q": {
                    **_finite_summary(median_values),
                    "values_by_capture": capture_summaries,
                },
                "capture_level_window_mean_q": _finite_summary(mean_values),
                "within_capture_window_q_span": _finite_summary(span_values),
                "within_capture_window_q_population_standard_deviation": (
                    _finite_summary(within_capture_sd)
                ),
            })
    return results


def analyze_tx021_microblocks(plan_path: str | Path, run_order_path: str | Path, *,
                              repo_root: str | Path) -> dict[str, Any]:
    """Verify completed TX021 evidence and derive fixed-window descriptive q."""
    root = Path(repo_root).resolve()
    plan_file = _repo_file(root, str(plan_path), "preregistration")
    run_file = _repo_file(root, str(run_order_path), "run-order receipt")
    plan_rel = _repo_rel(plan_file, root)
    run_rel = _repo_rel(run_file, root)
    plan_bytes = plan_file.read_bytes()
    run_bytes = run_file.read_bytes()
    plan = _json_object(plan_file, "preregistration")
    run = _json_object(run_file, "run-order receipt")
    plan_sha = _sha256(plan_bytes)
    run_sha = _sha256(run_bytes)

    if plan.get("schema") != "sdr8266-tx021-source-state-preregistration/1":
        raise ValueError("input plan is not the frozen TX021 source-state preregistration")
    if plan.get("result") != "NOT-RUN":
        raise ValueError("TX021 preregistration must retain its frozen NOT-RUN state")
    if plan.get("mission") != "SDR8266-RX-001":
        raise ValueError("TX021 preregistration mission identifier is unexpected")
    design = plan.get("design")
    if (not isinstance(design, dict) or design.get("sample_count") != SAMPLE_COUNT
            or design.get("rows") != EXPECTED_CAPTURE_COUNT
            or design.get("blocks") != 6):
        raise ValueError("TX021 design must specify 18 complete 2,048-word captures")

    outputs = plan.get("outputs")
    if not isinstance(outputs, dict):
        raise ValueError("TX021 plan output links are missing")
    if (outputs.get("preregistration") != plan_rel
            or outputs.get("run_order") != run_rel):
        raise ValueError("supplied plan/run-order paths do not match frozen output links")
    if run.get("schema") != "sdr8266-tx021-source-state-run-order/1":
        raise ValueError("run-order schema is not the TX021 source-state run")
    if (run.get("result") != "PASS"
            or run.get("completed_sequence_count") != EXPECTED_CAPTURE_COUNT
            or run.get("capture_retry_count") != 0
            or run.get("all_devices_radio_off_verified") is not True
            or run.get("restoration_result") != "PASS"):
        raise ValueError("TX021 run-order is not a complete no-retry, restored PASS")
    if (run.get("preregistration_file") != plan_rel
            or run.get("preregistration_sha256", "").upper() != plan_sha):
        raise ValueError("run-order does not bind to the supplied frozen preregistration")

    analysis_rel = outputs.get("analysis")
    analysis_path = _repo_file(root, analysis_rel, "original TX021 analysis")
    analysis = _json_object(analysis_path, "original TX021 analysis")
    if (analysis.get("created_from_run_order") != run_rel
            or analysis.get("preregistration_sha256", "").upper() != plan_sha
            or analysis.get("run_order_sha256", "").upper() != run_sha
            or analysis.get("acquisition_integrity") != "PASS"
            or analysis.get("run_execution_result") != "PASS"
            or analysis.get("source_state_validation") != "PASS"
            or analysis.get("restoration_result") != "PASS"
            or analysis.get("result") != "PASS"):
        raise ValueError("original TX021 analysis does not verify the plan/run/restoration chain")

    schedule = _schedule_rows(plan)
    run_rows = run.get("captures")
    if (not isinstance(run_rows, list) or len(run_rows) != EXPECTED_CAPTURE_COUNT
            or len(schedule) != len(run_rows)):
        raise ValueError("TX021 run-order rows do not match its frozen 18-row schedule")

    condition_counts = {condition: 0 for condition in CONDITIONS}
    verified: list[dict[str, Any]] = []
    for expected_sequence, (plan_row, run_row) in enumerate(zip(schedule, run_rows), start=1):
        if plan_row.get("sequence") != expected_sequence:
            raise ValueError("frozen TX021 schedule sequence is incomplete or reordered")
        condition = plan_row.get("condition")
        if condition not in condition_counts:
            raise ValueError("frozen TX021 schedule has an unknown condition")
        condition_counts[condition] += 1
        if run_row.get("sequence") != expected_sequence:
            raise ValueError("TX021 run-order sequence differs from frozen schedule")
        verified.append(_verify_capture_link(root, plan, plan_sha, plan_row, run_row))
    if condition_counts != {condition: 6 for condition in CONDITIONS}:
        raise ValueError("TX021 schedule must contain six captures per condition")

    captures: list[dict[str, Any]] = []
    for record in verified:
        item = {key: value for key, value in record.items() if key != "square_sums"}
        square_sums = record["square_sums"]
        item["window_summaries"] = [
            _window_records(square_sums, window_size) for window_size in WINDOW_SIZES
        ]
        captures.append(item)

    return {
        "schema": "sdr8266-tx021-raw32-microblock-analysis/1",
        "integrity_result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "claim_class": "OFFLINE-DERIVED",
        "mission": plan["mission"],
        "experiment": "TX021_SOURCE_STATE_MICROBLOCK_REANALYSIS",
        "source_plan": {"path": plan_rel, "sha256": plan_sha},
        "source_run_order": {"path": run_rel, "sha256": run_sha},
        "source_original_analysis": {
            "path": _repo_rel(analysis_path, root),
            "sha256": _path_sha256(analysis_path, "original TX021 analysis"),
            "result": analysis["result"],
        },
        "capture_count": len(captures),
        "condition_capture_counts": condition_counts,
        "independence_unit": "scheduled complete capture",
        "window_relationship": "contiguous non-overlapping nested windows within each capture",
        "sample_definition": {
            "sample_count_per_capture": SAMPLE_COUNT,
            "encoding": RAW32_ENCODING,
            "i_code": "signed low 10 bits of each little-endian 32-bit word",
            "q_code": "signed bits 10..19 of each little-endian 32-bit word; sign convention is inverted for complex I/Q, but q uses the squared code magnitude",
            "upper_word_bits": "bits 20..31 are ignored and remain opaque",
            "q_formula": "sqrt(mean((A/512)^2 + (B/512)^2))",
            "sample_rate": "not used to assign time; physical sample clock remains uncalibrated",
        },
        "analysis_method": {
            "window_sizes_samples": list(WINDOW_SIZES),
            "window_alignment": "fixed-size windows start at sample index 0; no overlap; no remainder",
            "window_sample_range_formula": "window index j uses [j * window_size, (j + 1) * window_size)",
            "per_window_metric": "descriptive signed-10 code-domain q only",
            "threshold_classification": "none",
            "threshold_fit": "none",
            "window_independence_claim": False,
            "chip_or_symbol_recovery": "not attempted",
        },
        "captures": captures,
        "condition_summaries": _condition_summaries(captures),
        "interpretation_limits": [
            "The complete scheduled capture is the replicate; windows are nested subsamples and do not increase the capture count.",
            "These summaries do not classify any window with TX021's q=0.16 threshold and do not fit a threshold.",
            "They do not identify RF source, establish calibrated amplitude/frequency, or recover a chip or symbol sequence.",
            "The ARM-only condition remains PHY-prepared gate-off and is not a verified RF-off sham.",
        ],
    }
