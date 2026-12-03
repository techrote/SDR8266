#!/usr/bin/env python3
"""Independently verify a completed RAW32 gain-step campaign and its gates."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import raw32_longcode_bank as source_method  # noqa: E402
from sdr8266 import rawburst_longcode_bank as bank_method  # noqa: E402
from sdr8266.rawburst_gain_step_capture import GAIN_VERSION  # noqa: E402
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402
import preregister_raw32_gain_step as prereg  # noqa: E402

RUN_SCHEMA = prereg.RUN_SCHEMA
INSTALL_SCHEMA = "sdr8266-raw32-gain-step-installation/1"
RESTORE_SCHEMA = "sdr8266-raw32-gain-step-restoration/1"
CAPTURE_BYTES = 32 * 64 * 4
METADATA_BYTES = 32 * 20
ACTIVE_EVENTS = prereg.ACTIVE_EVENTS
_HEX = re.compile(r"[0-9A-Fa-f]{8}\Z")
_SHA256 = re.compile(r"[0-9A-Fa-f]{64}\Z")
REFERENCE_CODE_BITS = "1000110111010100001001011001111"
REFERENCE_CORRELATION_THRESHOLD = 0.80
REFERENCE_SCORE_STATISTIC = "absolute Pearson correlation of row q against centered fixed OOK code"
REFERENCE_ROW_MAPPING = "rows 0..30 map directly to chips 0..30; no alignment search"
REFERENCE_ASSOCIATION_LIMIT = (
    "The 0.80 threshold is synthetic-method qualified only; it is not a physical "
    "false-alarm threshold or calibrated RF measurement."
)


def _reference_upper12_word_histogram(payload: bytes, *,
                                      capture_ids: list[str] | None = None
                                      ) -> dict[str, Any]:
    """Count bits 20..31 independently across each complete RAW32 bank."""
    counts: dict[int, int] = {}
    for offset in range(0, CAPTURE_BYTES, 4):
        value = struct.unpack_from("<I", payload, offset)[0] >> 20
        counts[value] = counts.get(value, 0) + 1
    result: dict[str, Any] = {
        "field": "word >> 20",
        "bit_positions_zero_based": list(range(20, 32)),
        "rows_zero_based_inclusive": list(range(32)),
        "guard_row_31_included": True,
        "word_count": CAPTURE_BYTES // 4,
        "distinct_value_count": len(counts),
        "value_counts": [
            {"value_hex": f"0x{value:03X}", "count": counts[value]}
            for value in sorted(counts)
        ],
    }
    if capture_ids is not None:
        result["capture_count"] = len(capture_ids)
        result["capture_ids"] = list(capture_ids)
    return result


class VerificationError(ValueError):
    pass


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise VerificationError(message)


def _path(value: str | Path, label: str) -> Path:
    return prereg._repo_path(value, label)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _map_elf_sha256(receipt: dict[str, Any]) -> str:
    """Independently read either supported static-map ELF hash field."""
    values = [receipt[key] for key in ("elf_sha256", "target_elf_sha256")
              if key in receipt]
    _need(bool(values) and all(isinstance(value, str) and _SHA256.fullmatch(value)
                               for value in values),
          "gain target map receipt must contain a valid ELF SHA-256")
    normalized = {value.upper() for value in values}
    _need(len(normalized) == 1,
          "gain target map receipt contains conflicting ELF SHA-256 values")
    return normalized.pop()


def _verify_map_elf_binding(map_receipt: dict[str, Any], target_elf_sha256: Any) -> None:
    _need(isinstance(target_elf_sha256, str) and _SHA256.fullmatch(target_elf_sha256) is not None
          and _map_elf_sha256(map_receipt) == target_elf_sha256.upper(),
          "gain target map receipt does not qualify the exact image ELF")


def _verify_target_map_receipt(map_receipt: dict[str, Any],
                              target_elf_sha256: Any) -> None:
    geometry = map_receipt.get("geometry_validation")
    _need(map_receipt.get("schema") == "sdr8266-rawburst-bank-runtime-map/1" and
          map_receipt.get("claim_class") == "TARGET-LAYOUT" and
          map_receipt.get("result") == "PASS" and isinstance(geometry, dict) and
          geometry.get("result") == "PASS",
          "gain target map receipt is not a passing target-layout qualification")
    _verify_map_elf_binding(map_receipt, target_elf_sha256)


def _reference_payload_metrics(payload: bytes) -> dict[str, Any]:
    """Independent fixed RAW32 discriminator and zero-lag row-q scorer.

    This deliberately uses only standard-library byte, integer, and math
    operations. The code bits and score geometry are frozen here rather than
    imported from the primary analysis module.
    """
    _need(isinstance(payload, bytes) and len(payload) == CAPTURE_BYTES,
          "reference scorer requires exactly 8,192 RAW32 payload bytes")
    row_q: list[float] = []
    outside_a = 0
    outside_b = 0
    for row_index in range(32):
        energy = 0
        row_offset = row_index * 64 * 4
        for sample_index in range(64):
            word = struct.unpack_from("<I", payload, row_offset + sample_index * 4)[0]
            lanes = (word & 0x3FF, (word >> 10) & 0x3FF)
            signed_lanes = []
            for lane_index, lane in enumerate(lanes):
                if row_index < 31 and ((lane >> 9) & 1) != ((lane >> 8) & 1):
                    if lane_index == 0:
                        outside_a += 1
                    else:
                        outside_b += 1
                signed_lanes.append(lane - 0x400 if lane & 0x200 else lane)
            energy += signed_lanes[0] * signed_lanes[0]
            energy += signed_lanes[1] * signed_lanes[1]
        row_q.append(math.sqrt(energy / 64.0) / 512.0)

    values = row_q[:31]
    code = [float(int(bit)) for bit in REFERENCE_CODE_BITS]
    value_mean = math.fsum(values) / 31.0
    code_mean = math.fsum(code) / 31.0
    centered_values = [value - value_mean for value in values]
    centered_code = [value - code_mean for value in code]
    value_energy = math.fsum(value * value for value in centered_values)
    code_energy = math.fsum(value * value for value in centered_code)
    if value_energy <= 0.0 or code_energy <= 0.0:
        signed_correlation = None
        absolute_correlation = None
    else:
        numerator = math.fsum(
            left * right for left, right in zip(centered_values, centered_code))
        signed_correlation = numerator / math.sqrt(value_energy * code_energy)
        signed_correlation = max(-1.0, min(1.0, signed_correlation))
        absolute_correlation = abs(signed_correlation)
    score_gate = (
        "NOT-SCORED" if absolute_correlation is None else
        "ABOVE-THRESHOLD" if absolute_correlation >= REFERENCE_CORRELATION_THRESHOLD else
        "AT-OR-BELOW-THRESHOLD"
    )
    outside_total = outside_a + outside_b
    return {
        "outside_signed9_lane_code_count": outside_total,
        "lane_a_outside_signed9_count": outside_a,
        "lane_b_outside_signed9_count": outside_b,
        "upper12_word_histogram": _reference_upper12_word_histogram(payload),
        "source_association": {
            "statistic": REFERENCE_SCORE_STATISTIC,
            "signed_correlation": signed_correlation,
            "absolute_correlation": absolute_correlation,
            "threshold": REFERENCE_CORRELATION_THRESHOLD,
            "score_gate": score_gate,
            "row_mapping": REFERENCE_ROW_MAPPING,
            "alignment_search": False,
            "rows_used_zero_based": list(range(31)),
        },
    }


def _reference_gain_step_science(
        assignments: list[dict[str, Any]],
        verified_captures: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute fixed endpoint and source-association gates from verified bytes."""
    gains = (0, 1, 2)
    states = ("source-off", "arm-only", "bounded-active")
    lane_codes_per_capture = 31 * 64 * 2
    _need(len(assignments) == 36 and len(verified_captures) == 36,
          "reference scorer requires the frozen 36-capture plan and payload set")
    assignment_by_id: dict[str, dict[str, Any]] = {}
    cell_counts = {(gain, state): 0 for gain in gains for state in states}
    for assignment in assignments:
        capture_id = assignment.get("capture_id")
        gain = assignment.get("gain_index")
        state = assignment.get("state")
        _need(isinstance(capture_id, str) and capture_id not in assignment_by_id and
              isinstance(gain, int) and not isinstance(gain, bool) and gain in gains and
              isinstance(state, str) and state in states,
              "reference scorer received a malformed or duplicate assignment")
        assignment_by_id[capture_id] = assignment
        cell_counts[(gain, state)] += 1
    _need(all(cell_counts[cell] == 4 for cell in cell_counts),
          "reference scorer plan must have four captures in each gain/state cell")

    captures_by_id: dict[str, dict[str, Any]] = {}
    for row in verified_captures:
        capture_id = row.get("capture_id")
        assignment = assignment_by_id.get(capture_id)
        _need(assignment is not None and capture_id not in captures_by_id and
              row.get("gain_index") == assignment.get("gain_index") and
              row.get("state") == assignment.get("state"),
              "reference capture identity/condition differs from frozen assignment")
        payload = row.get("payload_bytes")
        _need(isinstance(payload, bytes) and len(payload) == CAPTURE_BYTES and
              row.get("payload_sha256") == _sha256_bytes(payload),
              f"reference payload hash differs for {capture_id}")
        _need(isinstance(row.get("integrity_pass"), bool) and
              isinstance(row.get("source_event_eligible"), bool),
              f"reference gates must be boolean for {capture_id}")
        captures_by_id[capture_id] = {
            **{key: assignment[key] for key in ("capture_id", "gain_index", "state")},
            "payload_sha256": row["payload_sha256"].upper(),
            "integrity_pass": row["integrity_pass"],
            "source_event_eligible": row["source_event_eligible"],
            **_reference_payload_metrics(payload),
        }
    _need(set(captures_by_id) == set(assignment_by_id),
          "reference payload set is incomplete")
    captures = [captures_by_id[row["capture_id"]] for row in assignments]
    integrity_gate = "PASS" if all(row["integrity_pass"] for row in captures) else "FAIL"
    source_gate = "PASS" if all(row["source_event_eligible"] for row in captures) else "FAIL"

    by_gain: dict[str, Any] = {}
    candidate_pattern_gains: list[int] = []
    all_controls_zero = True
    gain0_control_count = 0
    gain0_active_count = 0
    for gain in gains:
        by_state: dict[str, Any] = {}
        for state in states:
            cell = [row for row in captures
                    if row["gain_index"] == gain and row["state"] == state]
            counts = [row["outside_signed9_lane_code_count"] for row in cell]
            ids = [row["capture_id"] for row in cell
                   if row["outside_signed9_lane_code_count"] > 0]
            upper12_counts: dict[int, int] = {}
            for row in cell:
                for bin_row in row["upper12_word_histogram"]["value_counts"]:
                    value = int(bin_row["value_hex"], 16)
                    upper12_counts[value] = upper12_counts.get(value, 0) + bin_row["count"]
            by_state[state] = {
                "capture_count": len(cell),
                "capture_ids": [row["capture_id"] for row in cell],
                "captures_with_any_outside_code": len(ids),
                "capture_ids_with_any_outside_code": ids,
                "outside_signed9_lane_code_count": sum(counts),
                "lane_code_denominator": len(cell) * lane_codes_per_capture,
                "capture_counts": counts,
                "upper12_word_histogram": {
                    "field": "word >> 20",
                    "bit_positions_zero_based": list(range(20, 32)),
                    "rows_zero_based_inclusive": list(range(32)),
                    "guard_row_31_included": True,
                    "word_count": len(cell) * (CAPTURE_BYTES // 4),
                    "distinct_value_count": len(upper12_counts),
                    "value_counts": [
                        {"value_hex": f"0x{value:03X}", "count": upper12_counts[value]}
                        for value in sorted(upper12_counts)
                    ],
                    "capture_count": len(cell),
                    "capture_ids": [row["capture_id"] for row in cell],
                },
            }
        control_count = sum(
            by_state[state]["outside_signed9_lane_code_count"]
            for state in ("source-off", "arm-only"))
        all_controls_zero = all_controls_zero and control_count == 0
        if gain == 0:
            gain0_control_count = control_count
            gain0_active_count = by_state["bounded-active"][
                "outside_signed9_lane_code_count"]
        active_hits = by_state["bounded-active"]["captures_with_any_outside_code"]
        local_candidate_pattern = (
            gain in (1, 2) and active_hits >= 2 and control_count == 0 and
            gain0_control_count == 0 and gain0_active_count == 0
        )
        if local_candidate_pattern:
            candidate_pattern_gains.append(gain)
        by_gain[str(gain)] = {
            "states": by_state,
            "matched_control_outside_code_count": control_count,
            "active_captures_with_any_outside_code": active_hits,
            "gain0_baseline_outside_signed9_lane_code_count": (
                gain0_control_count + gain0_active_count if gain in (1, 2) else 0),
            "gain0_baseline_clean": (
                gain0_control_count == 0 and gain0_active_count == 0
                if gain in (1, 2) else None),
            "local_candidate_pattern_satisfied": local_candidate_pattern,
            "fixed_rule_satisfied_for_candidate_gain": False,
            "all_controls_across_gains_have_zero_outside_codes": False,
        }

    for entry in by_gain.values():
        entry["all_controls_across_gains_have_zero_outside_codes"] = all_controls_zero
    endpoint_rule_gains: list[int] = []
    for gain in (1, 2):
        entry = by_gain[str(gain)]
        fixed_rule = bool(entry["local_candidate_pattern_satisfied"] and all_controls_zero)
        entry["fixed_rule_satisfied_for_candidate_gain"] = fixed_rule
        if fixed_rule:
            endpoint_rule_gains.append(gain)

    association_by_gain: dict[str, Any] = {}
    association_qualifying_gains: list[int] = []
    for gain in gains:
        active = [row for row in captures
                  if row["gain_index"] == gain and row["state"] == "bounded-active"]
        controls = [row for row in captures
                    if row["gain_index"] == gain and
                    row["state"] in {"source-off", "arm-only"}]
        active_scores = [row["source_association"]["absolute_correlation"] for row in active]
        control_scores = [row["source_association"]["absolute_correlation"]
                          for row in controls]
        active_hits = sum(score is not None and score >= REFERENCE_CORRELATION_THRESHOLD
                          for score in active_scores)
        control_hits = sum(score is not None and score >= REFERENCE_CORRELATION_THRESHOLD
                           for score in control_scores)
        active_pass = len(active_scores) == 4 and all(
            score is not None and score >= REFERENCE_CORRELATION_THRESHOLD
            for score in active_scores)
        controls_pass = len(control_scores) == 8 and all(
            score is not None and score < REFERENCE_CORRELATION_THRESHOLD
            for score in control_scores)
        association_pass = active_pass and controls_pass
        if association_pass:
            association_qualifying_gains.append(gain)
        association_by_gain[str(gain)] = {
            "result": "PASS" if association_pass else "FAIL",
            "threshold": REFERENCE_CORRELATION_THRESHOLD,
            "active_capture_count": len(active_scores),
            "active_scores_absolute_correlation": active_scores,
            "active_captures_at_or_above_threshold": active_hits,
            "all_four_active_at_or_above_threshold": active_pass,
            "control_capture_count": len(control_scores),
            "control_scores_absolute_correlation": control_scores,
            "controls_at_or_above_threshold": control_hits,
            "all_eight_controls_below_threshold": controls_pass,
            "interpretation_limit": REFERENCE_ASSOCIATION_LIMIT,
        }

    all_procedural_gates_pass = integrity_gate == "PASS" and source_gate == "PASS"
    qualifying_gain_indices = endpoint_rule_gains if all_procedural_gates_pass else []
    endpoint_positive = bool(qualifying_gain_indices)
    outcome_reasons: list[str] = []
    if integrity_gate != "PASS":
        outcome_reasons.append("CAPTURE_INTEGRITY_NOT_PASS")
    if source_gate != "PASS":
        outcome_reasons.append("SOURCE_EVENT_ELIGIBILITY_NOT_PASS")
    if not all_controls_zero:
        outcome_reasons.append("CONTROL_ENDPOINTS_PRESENT_ACROSS_GAINS")
    if not candidate_pattern_gains:
        outcome_reasons.append("NO_GAIN_1_OR_2_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE")
    elif not endpoint_rule_gains:
        outcome_reasons.append("LOCAL_ENDPOINT_PATTERN_BLOCKED_BY_GLOBAL_CONTROL_ENDPOINT")
    if endpoint_positive:
        outcome_reasons.append("FIXED_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE_SATISFIED")
    if gain0_control_count:
        outcome_reasons.append("GAIN0_CONTROL_BASELINE_CONTAMINATED")
    if gain0_active_count:
        outcome_reasons.append("GAIN0_ACTIVE_BASELINE_CONTAMINATED")

    controlled_pattern_gains = sorted(
        set(candidate_pattern_gains) & set(association_qualifying_gains))
    controlled_endpoint_gains = sorted(
        set(endpoint_rule_gains) & set(association_qualifying_gains))
    controlled_qualifying_gains = (
        controlled_endpoint_gains if all_procedural_gates_pass else [])
    controlled_positive = bool(controlled_qualifying_gains)
    controlled_reasons: list[str] = []
    if integrity_gate != "PASS":
        controlled_reasons.append("CAPTURE_INTEGRITY_NOT_PASS")
    if source_gate != "PASS":
        controlled_reasons.append("SOURCE_EVENT_ELIGIBILITY_NOT_PASS")
    if not all_controls_zero:
        controlled_reasons.append("CONTROL_ENDPOINTS_PRESENT_ACROSS_GAINS")
    if not candidate_pattern_gains:
        controlled_reasons.append("ENDPOINT_RULE_NOT_SATISFIED")
    elif not endpoint_rule_gains:
        controlled_reasons.append("ENDPOINT_RULE_BLOCKED_BY_GLOBAL_CONTROL_ENDPOINT")
    elif not controlled_endpoint_gains:
        controlled_reasons.append("NO_ENDPOINT_GAIN_PASSES_SOURCE_ASSOCIATION")
    if controlled_positive:
        controlled_reasons.append("CONTROLLED_SOURCE_GAIN_EXPANSION_RULE_SATISFIED")

    return {
        "capture_count": len(captures),
        "acquisition_integrity_gate": integrity_gate,
        "source_event_eligibility_gate": source_gate,
        "all_controls_have_zero_outside_codes_across_all_gains": all_controls_zero,
        "gain0_control_outside_signed9_lane_code_count": gain0_control_count,
        "gain0_controls_have_zero_outside_codes": gain0_control_count == 0,
        "scientific_disposition": "PASS" if endpoint_positive else "INCONCLUSIVE",
        "candidate_pattern_gain_indices": candidate_pattern_gains,
        "endpoint_rule_gain_indices": endpoint_rule_gains,
        "qualifying_gain_indices": qualifying_gain_indices,
        "gain0_baseline": {
            "outside_signed9_lane_code_count": gain0_control_count + gain0_active_count,
            "active_outside_signed9_lane_code_count": gain0_active_count,
            "control_outside_signed9_lane_code_count": gain0_control_count,
            "clean": gain0_control_count == 0 and gain0_active_count == 0,
        },
        "source_association_gate_by_gain": association_by_gain,
        "source_association_qualifying_gain_indices": association_qualifying_gains,
        "controlled_source_expansion": {
            "disposition": "PASS" if controlled_positive else "INCONCLUSIVE",
            "local_endpoint_pattern_and_association_gain_indices": controlled_pattern_gains,
            "endpoint_rule_and_association_gain_indices": controlled_endpoint_gains,
            "qualifying_gain_indices": controlled_qualifying_gains,
            "requires_all_acquisition_integrity_gates_pass": True,
            "requires_all_source_event_eligibility_gates_pass": True,
            "requires_same_gain_endpoint_rule_and_source_association_pass": True,
            "result_reasons": controlled_reasons,
        },
        "outcome_reasons": outcome_reasons,
        "by_gain": by_gain,
        "captures": captures,
    }


def _assert_reference_subset(actual: Any, expected: Any, label: str) -> None:
    """Compare fixed numeric/gate fields, allowing only float rounding noise."""
    if isinstance(expected, dict):
        _need(isinstance(actual, dict), f"primary report {label} is not an object")
        for key, value in expected.items():
            _need(key in actual, f"primary report is missing {label}.{key}")
            _assert_reference_subset(actual[key], value, f"{label}.{key}")
    elif isinstance(expected, list):
        _need(isinstance(actual, list) and len(actual) == len(expected),
              f"primary report {label} list length differs from reference")
        for index, (got, want) in enumerate(zip(actual, expected)):
            _assert_reference_subset(got, want, f"{label}[{index}]")
    elif isinstance(expected, float):
        _need(isinstance(actual, (int, float)) and not isinstance(actual, bool) and
              math.isclose(float(actual), expected, rel_tol=1e-12, abs_tol=1e-12),
              f"primary report {label} differs from independent numeric reference")
    else:
        _need(type(actual) is type(expected) and actual == expected,
              f"primary report {label} differs from independent reference")


def _compare_scientific_reference(primary: dict[str, Any], reference: dict[str, Any],
                                  manifest_path: Path) -> None:
    """Require the stored analyzer's numeric and gate outputs to match replay."""
    _need(primary.get("schema") == "sdr8266-raw32-gain-step-analysis/2" and
          primary.get("analysis_result") == "PASS" and
          primary.get("claim_class") == "HOST-DESCRIPTIVE",
          "stored primary analysis has an unexpected schema or result")
    _assert_reference_subset(primary, reference, "report")
    _assert_reference_subset(primary.get("input_manifest"), {
        "file": manifest_path.name,
        "sha256": _sha256(manifest_path),
        "payload_directory": ".",
    }, "input_manifest")


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VerificationError(f"cannot read {label}: {path}") from exc
    _need(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def _verify_artifact(entry: dict[str, Any], label: str) -> None:
    receipt_path = _path(entry.get("receipt_file", ""), f"{label} receipt")
    image_path = _path(entry.get("image_file", ""), f"{label} image")
    _need(receipt_path.is_file() and _sha256(receipt_path) == entry.get("receipt_sha256"),
          f"{label} build receipt hash differs from plan")
    _need(image_path.is_file() and image_path.stat().st_size == entry.get("image_bytes") and
          _sha256(image_path) == entry.get("image_sha256"),
          f"{label} image bytes/hash differ from plan")
    receipt = _read_json(receipt_path, f"{label} build receipt")
    _need(receipt.get("result") == "PASS" and receipt.get("specimen") == entry.get("specimen"),
          f"{label} build receipt is not the exact passing specimen")
    if label == "receiver_target":
        map_path = _path(entry.get("map_receipt_file", ""), "gain target map receipt")
        _need(map_path.is_file() and _sha256(map_path) == entry.get("map_receipt_sha256"),
              "gain target map receipt hash differs from plan")
        map_receipt = _read_json(map_path, "gain target map receipt")
        _verify_target_map_receipt(map_receipt,
                                   receipt.get("target_elf_sha256"))


def _verify_fixed_layout_record(record: Any) -> None:
    """Independently validate the hash-bound physical layout in the plan."""
    required = {
        "schema", "height_reference", "source", "receiver", "separation",
        "bearing_zero_axis", "cable_routing", "nearby_conductors",
        "placement_procedure", "fixation_method",
    }
    _need(isinstance(record, dict) and set(record) == required,
          "fixed-layout record fields are missing or unknown")
    _need(record.get("schema") == prereg.FIXED_LAYOUT_SCHEMA,
          "fixed-layout record schema is unsupported")

    def description(value: Any, label: str) -> None:
        _need(isinstance(value, str) and len(value.strip()) >= 8,
              f"fixed-layout {label} is missing or too short")
        normalized = value.strip().casefold()
        _need(not any(token in normalized for token in
                      ("unknown", "tbd", "todo", "n/a", "not measured", "not recorded")),
              f"fixed-layout {label} contains a placeholder")

    def number(value: Any, label: str, minimum: float,
               maximum: float | None = None) -> None:
        try:
            finite = math.isfinite(value)
        except (OverflowError, TypeError):
            finite = False
        _need(not isinstance(value, bool) and isinstance(value, (int, float)) and finite and
              value >= minimum and (maximum is None or value < maximum),
              f"fixed-layout {label} is not a finite in-range JSON number")

    description(record.get("height_reference"), "height_reference")
    for field, alias in (("source", "B"), ("receiver", "A")):
        board = record.get(field)
        _need(isinstance(board, dict) and set(board) ==
              {"board_alias", "reference_point", "height_m", "orientation"},
              f"fixed-layout {field} fields are incomplete or unknown")
        _need(board.get("board_alias") == alias,
              f"fixed-layout {field} must identify Board {alias}")
        description(board.get("reference_point"), f"{field}.reference_point")
        number(board.get("height_m"), f"{field}.height_m", 0.0)
        description(board.get("orientation"), f"{field}.orientation")

    separation = record.get("separation")
    _need(isinstance(separation, dict) and set(separation) == {
        "distance_m", "measurement_method", "from_reference_point",
        "to_reference_point", "bearing_degrees", "bearing_convention",
    }, "fixed-layout separation fields are incomplete or unknown")
    number(separation.get("distance_m"), "separation.distance_m", 0.0)
    _need(separation.get("distance_m") > 0,
          "fixed-layout separation distance must be greater than zero")
    description(separation.get("measurement_method"), "separation.measurement_method")
    _need(separation.get("from_reference_point") == record["source"]["reference_point"] and
          separation.get("to_reference_point") == record["receiver"]["reference_point"],
          "fixed-layout separation reference points do not match source and receiver")
    number(separation.get("bearing_degrees"), "separation.bearing_degrees", 0.0, 360.0)
    conventions = {
        "clockwise_from_true_north_receiver_to_source",
        "clockwise_from_magnetic_north_receiver_to_source",
        "clockwise_from_local_axis_receiver_to_source",
    }
    bearing_convention = separation.get("bearing_convention")
    _need(isinstance(bearing_convention, str) and bearing_convention in conventions,
          "fixed-layout bearing convention is not explicit receiver-to-source clockwise bearing")
    if bearing_convention.endswith("local_axis_receiver_to_source"):
        description(record.get("bearing_zero_axis"), "bearing_zero_axis")
    else:
        _need(record.get("bearing_zero_axis") is None,
              "fixed-layout bearing_zero_axis is only valid with the local-axis convention")

    routing = record.get("cable_routing")
    _need(isinstance(routing, dict) and set(routing) == {"source", "receiver"},
          "fixed-layout cable routing must describe both boards")
    description(routing.get("source"), "cable_routing.source")
    description(routing.get("receiver"), "cable_routing.receiver")
    conductors = record.get("nearby_conductors")
    _need(isinstance(conductors, dict) and set(conductors) == {"none_observed", "items"} and
          isinstance(conductors.get("none_observed"), bool) and
          isinstance(conductors.get("items"), list),
          "fixed-layout nearby-conductor inventory is malformed")
    items = conductors["items"]
    if conductors["none_observed"]:
        _need(not items, "fixed-layout none_observed inventory must have no items")
    else:
        _need(bool(items), "fixed-layout inventory must list observed conductors or explicitly state none_observed")
        for index, item in enumerate(items):
            _need(isinstance(item, dict) and set(item) ==
                  {"description", "location_relative_to_layout"},
                  f"fixed-layout conductor item {index} fields are incomplete or unknown")
            description(item.get("description"), f"nearby_conductors.items[{index}].description")
            description(item.get("location_relative_to_layout"),
                        f"nearby_conductors.items[{index}].location_relative_to_layout")
    description(record.get("placement_procedure"), "placement_procedure")
    description(record.get("fixation_method"), "fixation_method")


def _validate_plan(plan_path: Path, plan: dict[str, Any]) -> str:
    _need(plan.get("schema") == prereg.PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "plan must be an immutable NOT-RUN gain-step preregistration")
    seed = plan.get("schedule_seed")
    _need(isinstance(seed, str) and re.fullmatch(r"[0-9A-F]{16}", seed) is not None,
          "schedule seed is malformed")
    schedule = prereg.expected_schedule(int(seed, 16))
    _need(plan.get("schedule") == schedule, "frozen schedule does not match its seeded randomization")
    assignments = [
        {"capture_id": row["capture_id"], "gain_index": row["gain_index"],
         "state": row["condition"]}
        for row in schedule
    ]
    _need(plan.get("assignments") == assignments,
          "analysis assignments differ from the frozen schedule")
    closure = plan.get("implementation_file_sha256_normalized_lf")
    _need(isinstance(closure, dict) and set(closure) == set(prereg.IMPLEMENTATION_FILES),
          "plan implementation source closure differs from verifier")
    for relative, expected in closure.items():
        path = _path(relative, "implementation source")
        _need(path.is_file() and prereg._source_sha256(path) == expected,
              f"implementation source differs from plan: {relative}")
    artifacts = plan.get("artifacts", {})
    _need(set(artifacts) == {"receiver_target", "source_target", "restore_A", "restore_B"},
          "artifact set differs from the fixed Board A/B flash plan")
    for label, entry in artifacts.items():
        _verify_artifact(entry, label)
    _need(artifacts["receiver_target"].get("firmware_version") == GAIN_VERSION,
          "candidate firmware version differs from plan")
    _need(artifacts["source_target"].get("image_sha256") ==
          source_method._LONG_CODE_TX_PROFILE_021["image_sha256"],
          "source image is not the frozen TX 0.1.21 long-code build")
    _verify_fixed_layout_record(plan.get("fixed_layout"))
    _need(plan.get("scope", {}).get("receiver_alias") == "A" and
          plan.get("scope", {}).get("source_alias") == "B" and
          plan.get("scope", {}).get("untouched_alias") == "C" and
          plan.get("scope", {}).get("s3_operated") is False and
          plan.get("scope", {}).get("pico_hybrid_used") is False,
          "hardware scope differs from the ESP8266-only plan")
    return _sha256(plan_path)


def _verify_gain_fields(info: dict[str, Any], gain: int, label: str) -> None:
    expected = {
        "gain_profile_index": gain,
        "gain_profile_readback_verified": True,
        "gain_pbus_b2_a1": 454,
        "gain_pbus_b3_a1": 0,
        "gain_pbus_b3_a2": 6 + 8 * gain,
        "gain_layout": 50462976,
    }
    for key, value in expected.items():
        _need(info.get(key) == value, f"{label} {key} differs from profile {gain}")


def _verify_source_smoke(installation: dict[str, Any]) -> None:
    smoke = installation.get("receiver_gain_profile_smoke")
    _need(installation.get("receiver_gain_profile_smoke_result") == "PASS" and
          isinstance(smoke, dict) and smoke.get("result") == "PASS" and
          smoke.get("capture_started") is False and smoke.get("tx_started") is False,
          "installation lacks a passing no-capture/no-TX gain-profile smoke")
    profiles = smoke.get("profiles")
    _need(isinstance(profiles, list) and len(profiles) == 3,
          "gain-profile smoke must contain exactly indices 0, 1 and 2")
    for index, row in enumerate(profiles):
        _need(row.get("gain_index") == index and row.get("result") == "PASS" and
              row.get("capture_started") is False and row.get("tx_started") is False and
              row.get("off_ack") == "OFF ok",
              f"gain-profile smoke index {index} is incomplete or unsafe")
        init_text = row.get("init", "")
        init_fields = dict(re.findall(r"([a-z0-9_]+)=([^\s]+)", init_text))
        _need(init_text.startswith("INIT ok ") and init_fields.get("channel") == "1" and
              init_fields.get("rx_pll_offset_units") == "0" and
              init_fields.get("pll_offset_readback") == "false",
              f"gain-profile smoke INIT {index} is malformed or not centered")
        _verify_gain_fields({
            "gain_profile_index": int(init_fields.get("gain_profile_index", "-1")),
            "gain_profile_readback_verified": init_fields.get("gain_profile_readback_verified") == "true",
            "gain_pbus_b2_a1": int(init_fields.get("gain_pbus_b2_a1", "-1")),
            "gain_pbus_b3_a1": int(init_fields.get("gain_pbus_b3_a1", "-1")),
            "gain_pbus_b3_a2": int(init_fields.get("gain_pbus_b3_a2", "-1")),
            "gain_layout": int(init_fields.get("gain_layout", "-1")),
        }, index, f"gain-profile smoke INIT {index}")
        _verify_gain_fields(row.get("final_info", {}), index,
                            f"gain-profile smoke final INFO {index}")
        _need(row.get("final_info", {}).get("radio") == "off",
              f"gain-profile smoke index {index} did not end radio-off")
    before = smoke.get("source_before", {}).get("firmware", {})
    after = smoke.get("source_after", {}).get("firmware", {})
    stable_keys = ("firmware", "version", "protocol", "chip", "flash_bytes", "cpu_mhz",
                   "radio", "channel", "center_mhz", "tx_pll_offset_units", "ask",
                   "apwr_code", "capabilities", "tone_gate_off_readback",
                   "tx_clock_readback", "wifi_off_readback", "shutdown_checks_passed")
    _need(before.get("version") == after.get("version") == "0.1.21" and
          before.get("radio") == after.get("radio") == "off" and
          all(before.get(key) == after.get(key) for key in stable_keys),
          "Board B source must stay status-confirmed and off during selector smoke")


def _verify_installation(plan: dict[str, Any], installation: dict[str, Any],
                         plan_hash: str) -> None:
    _need(installation.get("schema") == INSTALL_SCHEMA and
          installation.get("result") == "PASS" and
          installation.get("preregistration_sha256") == plan_hash,
          "installation receipt is not a passing receipt for this plan")
    _need(installation.get("usb_identity_sha256_by_alias") ==
          plan.get("usb_identity_sha256_by_alias"),
          "installation identity map differs from plan")
    _need(installation.get("target_flash_attempted") is True and
          installation.get("flash_attempted_any") is True,
          "installation receipt does not record target flash attempts")
    boards = installation.get("boards", {})
    _need(set(boards) == {"A", "B"} and all(
        boards[alias].get("result") == "PASS" and
        boards[alias].get("flash_attempted") is True for alias in ("A", "B")),
        "only exact receiver A/source B target flashes must have passed")
    _need(boards["A"].get("flash", {}).get("readback_sha256_check") == "PASS" and
          boards["A"].get("flash", {}).get("readback", {}).get("readback_sha256") ==
          plan["artifacts"]["receiver_target"]["image_sha256"],
          "Board A candidate flash readback differs from plan")
    _need(boards["B"].get("flash", {}).get("readback_sha256_check") == "PASS" and
          boards["B"].get("flash", {}).get("readback", {}).get("readback_sha256") ==
          plan["artifacts"]["source_target"]["image_sha256"],
          "Board B source flash readback differs from plan")
    before = installation.get("original_application_readback", {})
    for alias in ("A", "B"):
        _need(before.get(alias, {}).get("result") == "PASS" and
              before[alias].get("readback_sha256") ==
              plan["artifacts"][f"restore_{alias}"]["image_sha256"],
              f"Board {alias} original image was not verified before replacement")
    _need(installation.get("board_C_flashed") in (None, False) and "C" not in boards,
          "Board C must remain untouched")
    _verify_source_smoke(installation)


def _file_from_bank(bank: dict[str, Any], key: str) -> Path:
    files = bank.get("files", {})
    value = files.get(key)
    _need(isinstance(value, str) and bool(value), f"bank receipt has no {key} path")
    path = Path(value)
    return path.resolve() if path.is_absolute() else _path(path, f"bank {key}")


def _verify_bank_capture(record: dict[str, Any], assignment: dict[str, Any],
                         identity: str) -> dict[str, Any]:
    _need(record.get("result") == "PASS" and record.get("capture_id") ==
          assignment["capture_id"] and record.get("gain_index") == assignment["gain_index"] and
          record.get("state") == assignment["condition"],
          f"capture record differs from frozen assignment {assignment['capture_id']}")
    bank_path = _path(record.get("bank_receipt_file", ""), "bank capture receipt")
    metadata_path = _path(record.get("metadata_file", ""), "bank metadata")
    payload_path = _path(record.get("payload_file", ""), "bank payload")
    source_path = _path(record.get("source_state_file", ""), "source-state receipt")
    _need(all(path.is_file() for path in (bank_path, metadata_path, payload_path, source_path)),
          f"capture {assignment['capture_id']} is missing a payload or sidecar")
    bank = _read_json(bank_path, "BANK32 gain-step capture receipt")
    metadata = metadata_path.read_bytes()
    payload = payload_path.read_bytes()
    _need(record.get("bank_receipt_sha256") == _sha256(bank_path) and
          record.get("metadata_sha256") == _sha256_bytes(metadata) and
          record.get("source_state_sha256") == _sha256(source_path),
          f"capture {assignment['capture_id']} sidecar hash differs from run receipt")
    bank_files = bank.get("files", {})
    _need(_path(bank_files.get("payload", ""), "bank-declared payload") == payload_path and
          _path(bank_files.get("metadata", ""), "bank-declared metadata") == metadata_path and
          _path(bank_files.get("receipt", ""), "bank-declared receipt") == bank_path,
          f"capture {assignment['capture_id']} BANK sidecar file map differs")
    _need(bank.get("schema") == "sdr8266-raw32-bank-capture/1" and
          bank.get("result") == "PASS" and bank.get("error") is None and
          bank.get("go_attempted") is True and bank.get("radio_off_verified") is True,
          f"capture {assignment['capture_id']} BANK receipt did not pass")
    _need(len(payload) == CAPTURE_BYTES and len(metadata) == METADATA_BYTES,
          f"capture {assignment['capture_id']} binary lengths differ from 32x64 profile")
    payload_sha = _sha256_bytes(payload)
    metadata_sha = _sha256_bytes(metadata)
    _need(payload_sha == bank.get("payload_sha256") == record.get("payload_sha256") and
          metadata_sha == bank.get("metadata_sha256"),
          f"capture {assignment['capture_id']} raw payload or metadata hash differs")
    data = bank.get("data", {})
    _need(data.get("payload_bytes") == CAPTURE_BYTES and
          data.get("metadata_bytes") == METADATA_BYTES and
          data.get("rows") == 32 and data.get("samples") == 64 and
          data.get("prefill") == "5AA" and data.get("first_seq", 0) > 0,
          f"capture {assignment['capture_id']} BANKDATA header differs from contract")
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    metadata_crc = zlib.crc32(metadata) & 0xFFFFFFFF
    _need(_HEX.fullmatch(str(data.get("payload_crc32", ""))) is not None and
          _HEX.fullmatch(str(data.get("metadata_crc32", ""))) is not None and
          payload_crc == int(data["payload_crc32"], 16) and
          metadata_crc == int(data["metadata_crc32"], 16) and
          bank.get("payload_crc32_host") == f"{payload_crc:08X}" and
          bank.get("metadata_crc32_host") == f"{metadata_crc:08X}",
          f"capture {assignment['capture_id']} CRC-32 does not reproduce")
    _need(all(value == "PASS" for value in bank.get("integrity", {}).values()),
          f"capture {assignment['capture_id']} did not pass every acquisition integrity flag")
    parsed_rows, parsed_lateness = bank_method._parse_metadata(
        metadata, period_us=100_000, time_sync=True)
    for row_index, row in enumerate(parsed_rows):
        row["expected_start_us"] = 1000 + row_index * 100_000
    _need(bank.get("rows") == parsed_rows and parsed_lateness <= 1000 and
          bank.get("metadata_start_lateness_us_max") == parsed_lateness,
          f"capture {assignment['capture_id']} binary row metadata does not reproduce")
    marker_mismatches = bank_method._validate_payload_markers(payload, data["first_seq"])
    _need(not marker_mismatches,
          f"capture {assignment['capture_id']} RAW32 marker sequence is corrupt")
    end = bank.get("end", {})
    _need(end.get("rows") == 32 and end.get("changed") == 2048 and
          end.get("outside") == 0 and end.get("guard") == 0 and
          end.get("radio_off") == 1 and end.get("missed_deadlines") == 0 and
          end.get("lease_ok") == 1 and end.get("prefill_words") == 2048 and
          end.get("prefill_mismatches") == 0 and end.get("max_lateness_us", 0) <= 1000,
          f"capture {assignment['capture_id']} BANKEND guards/counts/schedule fail")
    profile = bank.get("bank_profile", {})
    _need(profile.get("version") == GAIN_VERSION and profile.get("rows") == 32 and
          profile.get("samples_per_row") == 64 and profile.get("period_us") == 100000 and
          profile.get("first_us") == 1000 and profile.get("metadata_bytes") == 640 and
          profile.get("longcode_profile") is True and profile.get("time_sync") is True,
          f"capture {assignment['capture_id']} bank profile is not BANK32-GAIN-0.1.0")
    gain = assignment["gain_index"]
    init = bank.get("init", "")
    fields = dict(re.findall(r"([a-z0-9_]+)=([^\s]+)", init))
    _need(init.startswith("INIT ok ") and fields.get("channel") == "1" and
          fields.get("rx_pll_offset_units") == "0" and
          fields.get("pll_offset_readback") == "false" and
          fields.get("gain_profile_index") == str(gain) and
          fields.get("gain_profile_readback_verified") == "true" and
          fields.get("gain_pbus_b2_a1") == "454" and
          fields.get("gain_pbus_b3_a1") == "0" and
          fields.get("gain_pbus_b3_a2") == str(6 + 8 * gain) and
          fields.get("gain_layout") == "50462976",
          f"capture {assignment['capture_id']} INIT did not read back requested gain profile")
    for label in ("initial_info", "final_info"):
        info = bank.get(label, {})
        _need(info.get("firmware") == "sdr8266-rawburst" and
              info.get("version") == GAIN_VERSION and info.get("chip") == "ESP8266EX" and
              info.get("flash_bytes") == 4_194_304 and info.get("cpu_mhz") == 80 and
              info.get("map_safe") is True and info.get("raw32_gain_steps") is True,
              f"capture {assignment['capture_id']} {label} identity differs")
    _verify_gain_fields(bank["final_info"], gain,
                        f"capture {assignment['capture_id']} final INFO")
    _need(bank["final_info"].get("radio") == "off" and
          bank["final_info"].get("rx_pll_offset_units") == 0,
          f"capture {assignment['capture_id']} final receiver OFF/center failed")

    source_state = _read_json(source_path, "source-state receipt")
    _need(source_state.get("gain_index") == gain and
          source_state.get("capture_id") == assignment["capture_id"] and
          source_state.get("condition") == assignment["condition"] and
          source_state.get("board_alias") == "B" and
          source_state.get("usb_identity_sha256", "").upper() == identity,
          f"capture {assignment['capture_id']} source-state identity differs")
    eligibility = source_method.source_state_eligibility(
        source_state, assignment["condition"], bank)
    _need(eligibility.get("result") == "PASS" and
          source_state.get("source_event_eligibility", {}).get("result") == "PASS",
          f"capture {assignment['capture_id']} independent source-event eligibility failed")
    return {
        "capture_id": assignment["capture_id"],
        "gain_index": gain,
        "state": assignment["condition"],
        "payload_file": payload_path,
        "payload_bytes": payload,
        "payload_sha256": payload_sha,
        "integrity_pass": True,
        "source_event_eligible": True,
        "source_eligibility_replay": eligibility,
        "metadata_sha256": metadata_sha,
        "bank_receipt_sha256": _sha256(bank_path),
    }


def _verify_restoration(plan: dict[str, Any], restoration: dict[str, Any],
                        plan_hash: str) -> None:
    _need(restoration.get("schema") == RESTORE_SCHEMA and
          restoration.get("preregistration_sha256") == plan_hash and
          restoration.get("result") == "PASS" and
          restoration.get("all_restored") is True and
          restoration.get("all_board_radio_off") is True and
          restoration.get("board_C_flashed") is False,
          "final restoration/all-radio-off receipt did not pass")
    for alias in ("A", "B"):
        row = restoration.get("restored", {}).get(alias, {})
        artifact = plan["artifacts"][f"restore_{alias}"]
        _need(row.get("result") == "PASS" and
              row.get("readback", {}).get("readback_sha256") == artifact["image_sha256"] and
              row.get("readback", {}).get("readback_bytes") == artifact["image_bytes"],
              f"Board {alias} restoration does not match exact plan image")
    final = restoration.get("final_safe_off", {})
    _need(set(final) == set("ABC") and all(
        final[alias].get("result") == "PASS" and
        final[alias].get("radio_off_verified") is True for alias in "ABC"),
        "final A/B/C radio-off receipt is incomplete")


def verify(plan_path: Path, run_path: Path | None = None,
           installation_path: Path | None = None, analysis_path: Path | None = None,
           restoration_path: Path | None = None,
           association_path: Path | None = None) -> dict[str, Any]:
    plan_path = _path(plan_path, "gain-step plan")
    plan = _read_json(plan_path, "gain-step plan")
    plan_hash = _validate_plan(plan_path, plan)
    run_path = _path(run_path or plan["outputs"]["run"], "gain-step run receipt")
    installation_path = _path(installation_path or plan["outputs"]["installation"],
                               "gain-step installation receipt")
    analysis_path = _path(analysis_path or plan["outputs"]["analysis"],
                          "gain-step analysis report")
    restoration_path = _path(restoration_path or plan["outputs"]["restoration"],
                             "gain-step restoration receipt")
    association_path = _path(association_path or plan["outputs"]["association"],
                              "gain-step source-association report")
    run = _read_json(run_path, "gain-step run receipt")
    installation = _read_json(installation_path, "gain-step installation receipt")
    restoration = _read_json(restoration_path, "gain-step restoration receipt")
    _need(run.get("schema") == RUN_SCHEMA and run.get("preregistration_sha256") == plan_hash,
          "run receipt is not bound to this frozen plan")
    _need(run.get("result") == "CAPTURED_ALL_36" and
          run.get("schedule") == plan["schedule"] and
          run.get("assignments") == plan["assignments"] and
          run.get("acquisition_integrity_gate") == "PASS" and
          run.get("source_event_eligibility_gate") == "PASS" and
          run.get("restoration_result") == "PASS" and
          run.get("all_restored") is True and
          run.get("all_restored_radios_off") is True and
          run.get("restoration_file") == prereg._relative(restoration_path) and
          run.get("restoration_sha256") == _sha256(restoration_path),
          "run receipt is incomplete or procedural capture gates failed")
    _need(run.get("command_limits", {}).get("active_events_attempted") == ACTIVE_EVENTS and
          run.get("command_limits", {}).get("commanded_gate_on_ms_attempted") ==
          prereg.COMMAND_GATE_ON_CAP_MS and
          run.get("command_limits", {}).get("commanded_gate_on_ms_attempted") <=
          prereg.COMMAND_GATE_ON_CAP_MS,
          "run source command count/duration does not match the frozen 37.2 s cap")
    _verify_installation(plan, installation, plan_hash)
    _verify_restoration(plan, restoration, plan_hash)
    rows = run.get("captures", [])
    _need(isinstance(rows, list) and len(rows) == prereg.CAPTURE_COUNT,
          "run must contain 36 capture records")
    replayed = []
    for record, assignment in zip(rows, plan["schedule"]):
        replayed.append(_verify_bank_capture(
            record, assignment, plan["usb_identity_sha256_by_alias"]["B"]))

    manifest_path = _path(plan["outputs"]["analysis_manifest"], "analysis manifest")
    manifest = _read_json(manifest_path, "analysis manifest")
    _need(manifest.get("schema") == "sdr8266-raw32-gain-step-analysis-manifest/1" and
          manifest.get("plan", {}).get("assignments") == plan["assignments"] and
          run.get("analysis_manifest_file") == prereg._relative(manifest_path) and
          run.get("analysis_manifest_sha256") == _sha256(manifest_path),
          "analysis manifest differs from frozen assignments or run receipt")
    expected_manifest_captures = []
    for replayed_row in replayed:
        payload_path = replayed_row["payload_file"]
        expected_manifest_captures.append({
            "capture_id": replayed_row["capture_id"],
            "gain_index": replayed_row["gain_index"],
            "state": replayed_row["state"],
            "payload_file": payload_path.relative_to(manifest_path.parent).as_posix(),
            "payload_sha256": replayed_row["payload_sha256"],
            "integrity_pass": True,
            "source_event_eligible": True,
        })
    _need(manifest.get("captures") == expected_manifest_captures,
          "analysis manifest capture files do not bind to verified run payloads and gates")
    stored_report = _read_json(analysis_path, "stored endpoint/source-association report")
    _need(run.get("analysis_file") == prereg._relative(analysis_path) and
          run.get("analysis_sha256") == _sha256(analysis_path),
          "stored analysis report path/hash differs from run receipt")
    report = stored_report
    reference = _reference_gain_step_science(plan["assignments"], replayed)
    _compare_scientific_reference(report, reference, manifest_path)
    association = _read_json(association_path, "stored source-association report")
    _need(association == {
        "schema": "sdr8266-raw32-gain-step-association/1",
        "analysis_report_sha256": _sha256(analysis_path),
        "threshold_kind": "synthetic-method gate only; not a physical false-alarm calibration",
        "source_association_by_gain": report.get("source_association_gate_by_gain"),
    } and run.get("association_file") == prereg._relative(association_path) and
          run.get("association_sha256") == _sha256(association_path),
          "stored source-association artifact differs from fixed scorer replay")
    _need(report.get("capture_count") == prereg.CAPTURE_COUNT and
          report.get("acquisition_integrity_gate") == "PASS" and
          report.get("source_event_eligibility_gate") == "PASS",
          "independent analysis report did not pass capture/event gates")
    _need(report.get("source_association_gate_by_gain") is not None and
          report.get("controlled_source_expansion", {}).get("disposition") in
          {"PASS", "INCONCLUSIVE"},
          "analysis omitted fixed source-association/controlled-expansion fields")
    _need(run.get("receiver_source_association_by_gain") ==
          report.get("source_association_gate_by_gain") and
          run.get("endpoint_scientific_disposition") == report.get("scientific_disposition") and
          run.get("endpoint_science_gate") == report.get("scientific_disposition") and
          run.get("endpoint_gain0_baseline") == report.get("gain0_baseline") and
          run.get("controlled_source_expansion") == report.get("controlled_source_expansion") and
          run.get("receiver_source_association_gate") ==
          "ANALYZED; synthetic-method threshold only; see association artifact",
          "run receipt summary gates differ from independent analysis report")
    endpoint_result = report.get("scientific_disposition")
    controlled = report.get("controlled_source_expansion", {})
    restoration_pass = restoration.get("result") == "PASS"
    combined = {
        "disposition": ("PASS" if controlled.get("disposition") == "PASS" and restoration_pass
                        else "INCONCLUSIVE"),
        "endpoint_only_disposition": endpoint_result,
        "controlled_source_expansion_disposition": controlled.get("disposition"),
        "restoration_gate": "PASS" if restoration_pass else "FAIL",
        "qualifying_gain_indices": controlled.get("qualifying_gain_indices", []),
        "reasons": [] if controlled.get("disposition") == "PASS" and restoration_pass else
                   ["CONTROLLED_GAIN_EXPANSION_AND_RESTORATION_GATES_NOT_BOTH_PASS"],
    }
    return {
        "schema": "sdr8266-raw32-gain-step-verification/1",
        "verification_result": "PASS",
        "claim_class": "INDEPENDENT-HOST-EVIDENCE-REPLAY",
        "preregistration_sha256": plan_hash,
        "capture_count": len(replayed),
        "acquisition_integrity_gate": "PASS",
        "source_event_eligibility_gate": "PASS",
        "receiver_source_association_by_gain": report["source_association_gate_by_gain"],
        "endpoint_science_disposition": endpoint_result,
        "controlled_source_expansion": controlled,
        "restoration_gate": "PASS",
        "all_boards_radio_off": True,
        "combined_campaign_disposition": combined,
        "payload_hashes": [row["payload_sha256"] for row in replayed],
        "analysis_report_sha256": _sha256(analysis_path),
        "association_report_sha256": _sha256(association_path),
        "restoration_receipt_sha256": _sha256(restoration_path),
        "interpretation_limits": report.get("interpretation_limits", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--installation", type=Path)
    parser.add_argument("--analysis", type=Path)
    parser.add_argument("--restoration", type=Path)
    parser.add_argument("--association", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = verify(args.plan, args.run, args.installation, args.analysis,
                        args.restoration, args.association)
        payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output is None:
            sys.stdout.write(payload)
        else:
            output = _path(args.output, "verification output")
            _need(not output.exists(), f"refusing to overwrite verification output: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(payload, encoding="utf-8", newline="\n")
            print(json.dumps({"verification_result": report["verification_result"],
                              "combined_campaign_disposition":
                                  report["combined_campaign_disposition"]["disposition"],
                              "output": prereg._relative(output)}, sort_keys=True))
        return 0
    except (VerificationError, OSError, ValueError) as exc:
        print(f"gain-step verification failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
