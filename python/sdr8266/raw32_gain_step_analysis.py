"""Independent fixed-row analysis for a RAW32 gain-step discriminator.

The input is a frozen list of 36 assignments (gain 0, 1, 2 crossed with
source-off, ARM-only, bounded-active, four captures per cell) and matching
immutable capture records. Each record contains the raw 32-bit words and the
SHA-256 of their little-endian byte representation. Rows 0..30 are analyzed;
row 31 is excluded. This is a sample-code discriminator only.

The local candidate pattern is separate from the complete endpoint gate. A
gain 1 or 2 needs out-of-range codes in at least two of four bounded-active
captures, zero codes in its eight same-gain source-off/ARM-only controls, and
a clean gain-0 baseline across all twelve captures. A complete endpoint PASS
also requires all 24 controls across gains 0..2 to remain clean and all 36
integrity/source-event gates to pass. The source-association screen uses the
existing fixed zero-lag Pearson score independently. A controlled-source
expansion requires the complete endpoint and same-gain association rules.
No ADC, clipping, calibrated gain, RF-level, or sample-clock interpretation
is made. The versioned report also carries descriptive histograms of bits
20..31 for each complete capture and aggregates them by gain and source state;
these opaque upper-word summaries do not enter either fixed gate.
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from pathlib import Path
from typing import Any, Mapping, Sequence

from .raw32_longcode_bank import (
    CORRELATION_THRESHOLD,
    matched_code_correlation,
    row_q_values,
)


ANALYSIS_SCHEMA = "sdr8266-raw32-gain-step-analysis/2"
MANIFEST_SCHEMA = "sdr8266-raw32-gain-step-analysis-manifest/1"
GAINS = (0, 1, 2)
STATES = ("source-off", "arm-only", "bounded-active")
ROWS = 32
SCORED_ROWS = 31
SAMPLES_PER_ROW = 64
WORDS_PER_BANK = ROWS * SAMPLES_PER_ROW
SCORED_WORDS_PER_BANK = SCORED_ROWS * SAMPLES_PER_ROW
LANES_PER_WORD = 2
SCORED_LANE_CODES_PER_BANK = SCORED_WORDS_PER_BANK * LANES_PER_WORD
CAPTURES_PER_CELL = 4
EXPECTED_ASSIGNMENTS = len(GAINS) * len(STATES) * CAPTURES_PER_CELL
EXPECTED_PAYLOAD_BYTES = WORDS_PER_BANK * 4
_SHA256 = re.compile(r"[0-9A-Fa-f]{64}\Z")


class GainStepAnalysisError(ValueError):
    """Raised when a frozen schedule or a hash-bound capture is malformed."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise GainStepAnalysisError(message)


def _valid_int(value: Any, *, minimum: int | None = None,
               maximum: int | None = None) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool) and
            (minimum is None or value >= minimum) and
            (maximum is None or value <= maximum))


def _identity(row: Mapping[str, Any], label: str) -> tuple[str, int, str]:
    capture_id = row.get("capture_id")
    gain_index = row.get("gain_index")
    state = row.get("state")
    _need(isinstance(capture_id, str) and capture_id.strip() == capture_id and
          bool(capture_id), f"{label} capture_id must be a non-empty trimmed string")
    _need(_valid_int(gain_index) and gain_index in GAINS,
          f"{label} gain_index must be one of 0, 1, 2")
    _need(isinstance(state, str) and state in STATES,
          f"{label} state must be one of {', '.join(STATES)}")
    return capture_id, gain_index, state


def _validate_plan(assignments: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    _need(isinstance(assignments, (list, tuple)),
          "frozen plan assignments must be a list")
    _need(len(assignments) == EXPECTED_ASSIGNMENTS,
          f"frozen plan must contain exactly {EXPECTED_ASSIGNMENTS} assignments")
    normalized: list[dict[str, Any]] = []
    ids: set[str] = set()
    counts = {(gain, state): 0 for gain in GAINS for state in STATES}
    for index, assignment in enumerate(assignments, start=1):
        _need(isinstance(assignment, Mapping),
              f"plan assignment {index} must be an object")
        capture_id, gain_index, state = _identity(assignment, f"plan assignment {index}")
        _need(capture_id not in ids, f"duplicate capture_id in frozen plan: {capture_id}")
        ids.add(capture_id)
        counts[(gain_index, state)] += 1
        normalized.append({
            "sequence_index": index,
            "capture_id": capture_id,
            "gain_index": gain_index,
            "state": state,
        })
    for gain in GAINS:
        for state in STATES:
            _need(counts[(gain, state)] == CAPTURES_PER_CELL,
                  f"plan cell gain={gain} state={state} must contain exactly four captures")
    return normalized


def _words_to_bytes(words: Sequence[int], label: str) -> bytes:
    _need(isinstance(words, (list, tuple)), f"{label} words must be a list")
    _need(len(words) == WORDS_PER_BANK,
          f"{label} must contain exactly {WORDS_PER_BANK} words (32 rows x 64 samples)")
    payload = bytearray(EXPECTED_PAYLOAD_BYTES)
    offset = 0
    for index, word in enumerate(words):
        _need(_valid_int(word, minimum=0, maximum=0xFFFFFFFF),
              f"{label} word {index} must be an unsigned 32-bit integer")
        struct.pack_into("<I", payload, offset, word)
        offset += 4
    return bytes(payload)


def _count_outside_signed9(payload: bytes) -> tuple[int, int, int]:
    """Count out-of-signed-9 lane codes in fixed rows 0..30 only."""
    _need(len(payload) == EXPECTED_PAYLOAD_BYTES,
          "RAW32 payload size differs from the fixed bank layout")
    lane_a = lane_b = 0
    for (word,) in struct.iter_unpack("<I", payload[:SCORED_WORDS_PER_BANK * 4]):
        for lane_index, lane in enumerate((word & 0x3FF, (word >> 10) & 0x3FF)):
            # Signed-10 codes are in [-256, 255] exactly when bit 9 equals bit 8.
            if ((lane >> 9) & 1) != ((lane >> 8) & 1):
                if lane_index == 0:
                    lane_a += 1
                else:
                    lane_b += 1
    return lane_a + lane_b, lane_a, lane_b


def _upper12_word_histogram(payload: bytes, *, capture_ids: Sequence[str] | None = None
                            ) -> dict[str, Any]:
    """Describe opaque bits 20..31 across all words in one or more banks.

    The full bank is used, including row 31, because this is a transport-word
    summary rather than part of the fixed rows 0..30 discriminator.
    """
    counts: dict[int, int] = {}
    for (word,) in struct.iter_unpack("<I", payload):
        value = word >> 20
        counts[value] = counts.get(value, 0) + 1
    result: dict[str, Any] = {
        "field": "word >> 20",
        "bit_positions_zero_based": list(range(20, 32)),
        "rows_zero_based_inclusive": list(range(ROWS)),
        "guard_row_31_included": True,
        "word_count": len(payload) // 4,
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


def _canonical_plan_hash(plan: Sequence[Mapping[str, Any]]) -> str:
    data = json.dumps(
        [{key: row[key] for key in ("capture_id", "gain_index", "state")}
         for row in plan],
        sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode("ascii")
    return hashlib.sha256(data).hexdigest().upper()


def analyze_raw32_gain_step(
        plan_assignments: Sequence[Mapping[str, Any]],
        capture_records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate and analyze the frozen 36-capture gain-step record set.

    ``capture_records`` must provide ``capture_id``, ``gain_index``, ``state``,
    ``words`` (exactly 2,048 unsigned 32-bit integers), ``payload_sha256``,
    ``integrity_pass`` and ``source_event_eligible``. Payload hashes cover the
    exact 8,192-byte little-endian word stream. Eligibility flags must be real
    booleans; false flags make the scientific disposition INCONCLUSIVE but do
    not discard hash-valid descriptive counts.
    """
    plan = _validate_plan(plan_assignments)
    _need(isinstance(capture_records, (list, tuple)),
          "capture records must be a list")
    _need(len(capture_records) == EXPECTED_ASSIGNMENTS,
          f"capture records must contain exactly {EXPECTED_ASSIGNMENTS} rows")

    planned_by_id = {row["capture_id"]: row for row in plan}
    seen: set[str] = set()
    analyzed_by_id: dict[str, dict[str, Any]] = {}
    all_integrity_pass = True
    all_source_eligible = True
    for index, record in enumerate(capture_records, start=1):
        _need(isinstance(record, Mapping), f"capture record {index} must be an object")
        capture_id, gain, state = _identity(record, f"capture record {index}")
        _need(capture_id not in seen, f"duplicate capture record: {capture_id}")
        seen.add(capture_id)
        assignment = planned_by_id.get(capture_id)
        _need(assignment is not None, f"capture record is absent from frozen plan: {capture_id}")
        _need((gain, state) == (assignment["gain_index"], assignment["state"]),
              f"capture record condition differs from frozen plan: {capture_id}")

        integrity_pass = record.get("integrity_pass")
        source_event_eligible = record.get("source_event_eligible")
        _need(isinstance(integrity_pass, bool),
              f"{capture_id} integrity_pass must be a boolean")
        _need(isinstance(source_event_eligible, bool),
              f"{capture_id} source_event_eligible must be a boolean")
        all_integrity_pass = all_integrity_pass and integrity_pass
        all_source_eligible = all_source_eligible and source_event_eligible

        payload = _words_to_bytes(record.get("words"), capture_id)
        declared_hash = record.get("payload_sha256")
        _need(isinstance(declared_hash, str) and _SHA256.fullmatch(declared_hash) is not None,
              f"{capture_id} payload_sha256 must be 64 hexadecimal characters")
        actual_hash = hashlib.sha256(payload).hexdigest().upper()
        _need(actual_hash == declared_hash.upper(),
              f"{capture_id} payload SHA-256 differs from its word bytes")
        total, lane_a, lane_b = _count_outside_signed9(payload)
        upper12_histogram = _upper12_word_histogram(payload)
        association = matched_code_correlation(row_q_values(payload))
        analyzed_by_id[capture_id] = {
            "capture_id": capture_id,
            "gain_index": gain,
            "state": state,
            "payload_sha256": actual_hash,
            "integrity_pass": integrity_pass,
            "source_event_eligible": source_event_eligible,
            "rows_scored": SCORED_ROWS,
            "words_scored": SCORED_WORDS_PER_BANK,
            "lane_code_denominator": SCORED_LANE_CODES_PER_BANK,
            "outside_signed9_lane_code_count": total,
            "lane_a_outside_signed9_count": lane_a,
            "lane_b_outside_signed9_count": lane_b,
            "upper12_word_histogram": upper12_histogram,
            "source_association": {
                "statistic": association["statistic"],
                "signed_correlation": association["signed_correlation"],
                "absolute_correlation": association["absolute_correlation"],
                "threshold": CORRELATION_THRESHOLD,
                "score_gate": association["score_gate"],
                "row_mapping": association["row_mapping"],
                "alignment_search": False,
                "rows_used_zero_based": list(range(SCORED_ROWS)),
            },
        }

    missing = sorted(set(planned_by_id) - seen)
    _need(not missing, "capture records are missing frozen assignments: " + ", ".join(missing))

    captures = [analyzed_by_id[row["capture_id"]] for row in plan]
    by_gain: dict[str, Any] = {}
    candidate_pattern_gains: list[int] = []
    all_controls_zero = True
    gain0_control_endpoint_count = 0
    gain0_active_endpoint_count = 0
    for gain in GAINS:
        by_state: dict[str, Any] = {}
        for state in STATES:
            cell = [row for row in captures
                    if row["gain_index"] == gain and row["state"] == state]
            counts = [row["outside_signed9_lane_code_count"] for row in cell]
            any_ids = [row["capture_id"] for row in cell
                       if row["outside_signed9_lane_code_count"] > 0]
            upper12_counts: dict[int, int] = {}
            for row in cell:
                for bin_row in row["upper12_word_histogram"]["value_counts"]:
                    value = int(bin_row["value_hex"], 16)
                    upper12_counts[value] = upper12_counts.get(value, 0) + bin_row["count"]
            by_state[state] = {
                "capture_count": len(cell),
                "capture_ids": [row["capture_id"] for row in cell],
                "captures_with_any_outside_code": len(any_ids),
                "capture_ids_with_any_outside_code": any_ids,
                "outside_signed9_lane_code_count": sum(counts),
                "lane_code_denominator": len(cell) * SCORED_LANE_CODES_PER_BANK,
                "capture_counts": counts,
                "upper12_word_histogram": {
                    "field": "word >> 20",
                    "bit_positions_zero_based": list(range(20, 32)),
                    "rows_zero_based_inclusive": list(range(ROWS)),
                    "guard_row_31_included": True,
                    "word_count": len(cell) * WORDS_PER_BANK,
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
            for state in ("source-off", "arm-only")
        )
        all_controls_zero = all_controls_zero and control_count == 0
        if gain == 0:
            gain0_control_endpoint_count = control_count
            gain0_active_endpoint_count = by_state["bounded-active"][
                "outside_signed9_lane_code_count"]
        active_hits = by_state["bounded-active"]["captures_with_any_outside_code"]
        local_candidate_pattern_satisfied = (
            gain in (1, 2) and active_hits >= 2 and control_count == 0 and
            gain0_control_endpoint_count == 0 and gain0_active_endpoint_count == 0
        )
        if local_candidate_pattern_satisfied:
            candidate_pattern_gains.append(gain)
        by_gain[str(gain)] = {
            "states": by_state,
            "matched_control_outside_code_count": control_count,
            "active_captures_with_any_outside_code": active_hits,
            "gain0_baseline_outside_signed9_lane_code_count": (
                gain0_control_endpoint_count + gain0_active_endpoint_count
                if gain in (1, 2) else 0
            ),
            "gain0_baseline_clean": (
                gain0_control_endpoint_count == 0 and gain0_active_endpoint_count == 0
                if gain in (1, 2) else None
            ),
            "local_candidate_pattern_satisfied": local_candidate_pattern_satisfied,
            "fixed_rule_satisfied_for_candidate_gain": False,
            "all_controls_across_gains_have_zero_outside_codes": False,
        }

    endpoint_rule_gains: list[int] = []
    for entry in by_gain.values():
        entry["all_controls_across_gains_have_zero_outside_codes"] = all_controls_zero
    for gain in (1, 2):
        entry = by_gain[str(gain)]
        fixed_rule_satisfied = bool(
            entry["local_candidate_pattern_satisfied"] and all_controls_zero
        )
        entry["fixed_rule_satisfied_for_candidate_gain"] = fixed_rule_satisfied
        if fixed_rule_satisfied:
            endpoint_rule_gains.append(gain)

    source_association_by_gain: dict[str, Any] = {}
    association_qualifying_gains: list[int] = []
    for gain in GAINS:
        active = [row for row in captures
                  if row["gain_index"] == gain and row["state"] == "bounded-active"]
        controls = [row for row in captures
                    if row["gain_index"] == gain and
                    row["state"] in {"source-off", "arm-only"}]
        active_scores = [row["source_association"]["absolute_correlation"]
                         for row in active]
        control_scores = [row["source_association"]["absolute_correlation"]
                          for row in controls]
        active_hits = sum(
            isinstance(score, (int, float)) and score >= CORRELATION_THRESHOLD
            for score in active_scores
        )
        control_hits = sum(
            isinstance(score, (int, float)) and score >= CORRELATION_THRESHOLD
            for score in control_scores
        )
        active_pass = (
            len(active_scores) == 4 and
            all(isinstance(score, (int, float)) and
                score >= CORRELATION_THRESHOLD for score in active_scores)
        )
        controls_pass = (
            len(control_scores) == 8 and
            all(isinstance(score, (int, float)) and
                score < CORRELATION_THRESHOLD for score in control_scores)
        )
        association_pass = active_pass and controls_pass
        if association_pass:
            association_qualifying_gains.append(gain)
        source_association_by_gain[str(gain)] = {
            "result": "PASS" if association_pass else "FAIL",
            "threshold": CORRELATION_THRESHOLD,
            "active_capture_count": len(active_scores),
            "active_scores_absolute_correlation": active_scores,
            "active_captures_at_or_above_threshold": active_hits,
            "all_four_active_at_or_above_threshold": active_pass,
            "control_capture_count": len(control_scores),
            "control_scores_absolute_correlation": control_scores,
            "controls_at_or_above_threshold": control_hits,
            "all_eight_controls_below_threshold": controls_pass,
            "interpretation_limit": (
                "The 0.80 threshold is synthetic-method qualified only; it is not a "
                "physical false-alarm threshold or calibrated RF measurement."
            ),
        }

    integrity_gate = "PASS" if all_integrity_pass else "FAIL"
    source_gate = "PASS" if all_source_eligible else "FAIL"
    all_procedural_gates_pass = integrity_gate == "PASS" and source_gate == "PASS"
    qualifying_gain_indices = (
        endpoint_rule_gains if all_procedural_gates_pass else []
    )
    positive = bool(qualifying_gain_indices)
    reasons: list[str] = []
    if integrity_gate != "PASS":
        reasons.append("CAPTURE_INTEGRITY_NOT_PASS")
    if source_gate != "PASS":
        reasons.append("SOURCE_EVENT_ELIGIBILITY_NOT_PASS")
    if not all_controls_zero:
        reasons.append("CONTROL_ENDPOINTS_PRESENT_ACROSS_GAINS")
    if not candidate_pattern_gains:
        reasons.append("NO_GAIN_1_OR_2_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE")
    elif not endpoint_rule_gains:
        reasons.append("LOCAL_ENDPOINT_PATTERN_BLOCKED_BY_GLOBAL_CONTROL_ENDPOINT")
    if positive:
        reasons.append("FIXED_ENDPOINT_RULE_WITH_CLEAN_GAIN0_BASELINE_SATISFIED")
    if gain0_control_endpoint_count:
        reasons.append("GAIN0_CONTROL_BASELINE_CONTAMINATED")
    if gain0_active_endpoint_count:
        reasons.append("GAIN0_ACTIVE_BASELINE_CONTAMINATED")

    controlled_pattern_gains = sorted(
        set(candidate_pattern_gains) & set(association_qualifying_gains)
    )
    controlled_endpoint_gains = sorted(
        set(endpoint_rule_gains) & set(association_qualifying_gains)
    )
    controlled_qualifying_gains = (
        controlled_endpoint_gains if all_procedural_gates_pass else []
    )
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
        "schema": ANALYSIS_SCHEMA,
        "analysis_result": "PASS",
        "scientific_disposition": "PASS" if positive else "INCONCLUSIVE",
        "claim_class": "HOST-DESCRIPTIVE",
        "plan_assignment_count": len(plan),
        "plan_assignment_sha256": _canonical_plan_hash(plan),
        "capture_count": len(captures),
        "acquisition_integrity_gate": integrity_gate,
        "source_event_eligibility_gate": source_gate,
        "all_controls_have_zero_outside_codes_across_all_gains": all_controls_zero,
        "gain0_control_outside_signed9_lane_code_count": gain0_control_endpoint_count,
        "gain0_controls_have_zero_outside_codes": gain0_control_endpoint_count == 0,
        "fixed_discriminator": {
            "scored_rows_zero_based": list(range(SCORED_ROWS)),
            "excluded_guard_row_zero_based": SCORED_ROWS,
            "samples_per_row": SAMPLES_PER_ROW,
            "gain_indices": list(GAINS),
            "states": list(STATES),
            "captures_per_gain_state_cell": CAPTURES_PER_CELL,
            "lane_codes_per_capture": SCORED_LANE_CODES_PER_BANK,
            "outside_signed9_rule": "bit9 differs from bit8 in either 10-bit lane code; each lane code is counted separately",
            "positive_rule": "a candidate gain 1 or 2 has any outside code in at least 2 of 4 bounded-active captures, zero outside codes in all 8 source-off/ARM-only controls at that same gain, and zero outside codes in all 12 gain-0 baseline captures; an overall positive endpoint disposition additionally requires zero outside codes in every source-off/ARM-only control across gains 0..2 and all integrity/source-event eligibility gates across all 36 captures",
            "no_positive_disposition": "INCONCLUSIVE",
            "interpretation_limit": "A positive result rejects an invariant signed-9-range code support under these tested gain profiles only; it does not establish ADC provenance, analog clipping/saturation, calibrated gain, RF level, or sample-clock calibration.",
        },
        "candidate_pattern_gain_indices": candidate_pattern_gains,
        "endpoint_rule_gain_indices": endpoint_rule_gains,
        "qualifying_gain_indices": qualifying_gain_indices,
        "gain0_baseline": {
            "outside_signed9_lane_code_count": (
                gain0_control_endpoint_count + gain0_active_endpoint_count
            ),
            "active_outside_signed9_lane_code_count": gain0_active_endpoint_count,
            "control_outside_signed9_lane_code_count": gain0_control_endpoint_count,
            "clean": gain0_control_endpoint_count == 0 and gain0_active_endpoint_count == 0,
        },
        "source_association_gate_by_gain": source_association_by_gain,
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
        "outcome_reasons": reasons,
        "by_gain": by_gain,
        "captures": captures,
        "interpretation_limits": [
            "The lane decode is a fixed implementation convention over transported RAW32 words.",
            "The result concerns code support in fixed rows 0..30 only; row 31 is excluded.",
            "A positive result does not prove ADC provenance, analog clipping or saturation, RF level, calibrated gain in dB, or RF/sample-clock timing.",
            "No positive result is INCONCLUSIVE between sign extension, clamping and other transformations.",
            "The fixed source-association score is a separate sample-domain gate; it is not a physical false-alarm calibration or RF measurement.",
            "Upper-12 histograms summarize opaque bits 20..31 across all 2,048 words per capture, including guard row 31; they are descriptive only and do not enter the signed-lane or source-association gates.",
        ],
    }


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        _need(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise GainStepAnalysisError(f"invalid JSON numeric constant: {value}")


def _read_manifest_json(path: Path) -> tuple[dict[str, Any], bytes]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise GainStepAnalysisError(f"cannot read manifest: {exc}") from exc
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys,
                           parse_constant=_reject_constant)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise GainStepAnalysisError(f"cannot parse manifest JSON: {exc}") from exc
    _need(isinstance(value, dict), "analysis manifest must be a JSON object")
    return value, data


def _manifest_payload_path(base: Path, value: Any, capture_id: str) -> Path:
    _need(isinstance(value, str) and value.strip() == value and bool(value),
          f"{capture_id} payload_file must be a non-empty relative path")
    candidate = Path(value)
    _need(not candidate.is_absolute(), f"{capture_id} payload_file must be relative to manifest")
    resolved = (base / candidate).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError as exc:
        raise GainStepAnalysisError(
            f"{capture_id} payload_file escapes the manifest directory") from exc
    return resolved


def analyze_manifest(path: str | Path) -> dict[str, Any]:
    """Load a JSON manifest and its raw payloads, then return a pure report.

    Manifest schema::

      {
        "schema": "sdr8266-raw32-gain-step-analysis-manifest/1",
        "plan": {"assignments": [
          {"capture_id": "g0-off-1", "gain_index": 0, "state": "source-off"}, ...
        ]},
        "captures": [
          {"capture_id": "g0-off-1", "gain_index": 0, "state": "source-off",
           "payload_file": "captures/g0-off-1.raw32",
           "payload_sha256": "<SHA-256 of the 8,192 payload bytes>",
           "integrity_pass": true, "source_event_eligible": true}, ...
        ]
      }

    Payload paths are relative to the manifest directory and cannot escape it.
    Each file must contain exactly 2,048 little-endian uint32 words (32x64).
    """
    manifest_path = Path(path).resolve()
    manifest, manifest_bytes = _read_manifest_json(manifest_path)
    _need(manifest.get("schema") == MANIFEST_SCHEMA,
          f"manifest schema must be {MANIFEST_SCHEMA}")
    plan_obj = manifest.get("plan")
    _need(isinstance(plan_obj, Mapping) and isinstance(plan_obj.get("assignments"), list),
          "manifest plan must contain an assignments list")
    assignments = plan_obj["assignments"]
    capture_rows = manifest.get("captures")
    _need(isinstance(capture_rows, list), "manifest captures must be a list")

    records: list[dict[str, Any]] = []
    base = manifest_path.parent
    for index, row in enumerate(capture_rows, start=1):
        _need(isinstance(row, Mapping), f"manifest capture {index} must be an object")
        capture_id, gain, state = _identity(row, f"manifest capture {index}")
        payload_path = _manifest_payload_path(base, row.get("payload_file"), capture_id)
        try:
            payload = payload_path.read_bytes()
        except OSError as exc:
            raise GainStepAnalysisError(f"cannot read {capture_id} payload: {exc}") from exc
        _need(len(payload) == EXPECTED_PAYLOAD_BYTES,
              f"{capture_id} payload must be exactly {EXPECTED_PAYLOAD_BYTES} bytes")
        words = [word[0] for word in struct.iter_unpack("<I", payload)]
        records.append({
            "capture_id": capture_id,
            "gain_index": gain,
            "state": state,
            "words": words,
            "payload_sha256": row.get("payload_sha256"),
            "integrity_pass": row.get("integrity_pass"),
            "source_event_eligible": row.get("source_event_eligible"),
        })
    report = analyze_raw32_gain_step(assignments, records)
    report["input_manifest"] = {
        "file": manifest_path.name,
        "sha256": hashlib.sha256(manifest_bytes).hexdigest().upper(),
        "payload_directory": ".",
    }
    # Analysis output follows the frozen plan order, while manifests may
    # record captures in runner completion order. Bind file names by the
    # immutable capture identity rather than assuming both orders match.
    payload_file_by_capture_id = {
        row["capture_id"]: row["payload_file"] for row in capture_rows
    }
    for capture in report["captures"]:
        capture["payload_file"] = payload_file_by_capture_id[capture["capture_id"]]
    return report
