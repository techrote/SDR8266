#!/usr/bin/env python3
"""Independent stdlib replay of the frozen RAW32 long-code pilot scores.

This versioned verifier checks archived schedule and acquisition bytes, decodes
signed-10 RAW32 rows, and compares the fixed score classifications with the
production analysis. A verifier PASS reports replay agreement only; it does not
change or promote the campaign's scientific result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import struct
import sys
import zlib
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sdr8266-raw32-longcode-pilot-score-replay/2"
PLAN_SCHEMA = "sdr8266-raw32-longcode-pilot-preregistration/1"
RUN_SCHEMA = "sdr8266-raw32-longcode-pilot-run/1"
ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-pilot-campaign-analysis/1"
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
CODE_BITS = "1000110111010100001001011001111"
THRESHOLD = 0.80
ROW_COUNT = 32
SCORED_ROWS = 31
SAMPLES_PER_ROW = 64
PAYLOAD_BYTES = ROW_COUNT * SAMPLES_PER_ROW * 4
METADATA_BYTES = ROW_COUNT * 20
ROW_ZERO_US = 1_000
ROW_PERIOD_US = 100_000
MAX_LATENESS_US = 1_000
ROW_STATUS_OK = (65 << 16) | 64
PREFILL = 0x5AA
SCORE_TOLERANCE = 1e-12
RECEIVERS = ("A", "C")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
BLOCKS = 4


class VerificationError(ValueError):
    """Raised when frozen inputs, bytes, or production scores disagree."""


def _need(ok: bool, message: str) -> None:
    if not ok:
        raise VerificationError(message)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _bad_constant(value: str) -> None:
    raise VerificationError(f"invalid JSON numeric constant: {value}")


def _json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_bad_constant,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VerificationError(f"cannot read {label}: {exc}") from exc
    _need(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha_file(path: Path) -> str:
    return _sha(path.read_bytes())


def _finite_number(value: Any, label: str) -> float:
    _need(isinstance(value, (int, float)) and not isinstance(value, bool),
          f"{label} must be numeric")
    result = float(value)
    _need(math.isfinite(result), f"{label} must be finite")
    return result


def _close(observed: Any, expected: float | None, label: str) -> None:
    if expected is None:
        _need(observed is None, f"{label} must be null for a constant vector")
        return
    actual = _finite_number(observed, label)
    _need(math.isclose(actual, expected, rel_tol=SCORE_TOLERANCE,
                       abs_tol=SCORE_TOLERANCE),
          f"{label} differs from independent replay")


def _expected_schedule(seed: int) -> list[dict[str, Any]]:
    """Recreate the frozen block randomization without project imports."""
    _need(0 <= seed < 2**64, "schedule seed is outside unsigned 64-bit range")
    rng = random.Random(seed)
    schedule: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCKS + 1):
        condition_order = list(CONDITIONS)
        rng.shuffle(condition_order)
        for condition in condition_order:
            receiver_order = list(RECEIVERS)
            rng.shuffle(receiver_order)
            for receiver in receiver_order:
                sequence += 1
                schedule.append({
                    "sequence": sequence,
                    "block": block,
                    "receiver_alias": receiver,
                    "condition": condition,
                    "capture_id": f"LC{sequence:02d}",
                    "row_mapping": "row 0..30 to code chip 0..30; row 31 guard",
                })
    return schedule


def _validate_plan(plan: dict[str, Any]) -> list[dict[str, Any]]:
    _need(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "input is not the frozen long-code pilot preregistration")
    seed_text = plan.get("schedule_seed")
    _need(isinstance(seed_text, str) and len(seed_text) == 16 and
          all(char in "0123456789ABCDEF" for char in seed_text),
          "schedule seed must be 16 uppercase hexadecimal digits")
    schedule = _expected_schedule(int(seed_text, 16))
    _need(plan.get("schedule") == schedule,
          "preregistration schedule differs from the independently recreated schedule")

    detector = plan.get("analysis")
    expected_detector = {
        "threshold": THRESHOLD,
        "alignment_search": False,
        "polarity_search": "absolute value only",
        "guard_row_31_included": False,
        "same_detector_applied_to": list(CONDITIONS),
        "receiver_outcomes": "separate; no pooling",
        "receiver_pass_rule": (
            "all 4 bounded-active scores >=0.80 and all 8 source-off/ARM-only "
            "scores <0.80 for that receiver"),
    }
    _need(isinstance(detector, dict), "preregistered detector definition is missing")
    for key, expected in expected_detector.items():
        _need(detector.get(key) == expected,
              f"preregistered detector field {key} differs from v2 fixed scoring")

    profile = plan.get("receiver_profile")
    expected_profile = {
        "version": "BANK32-0.1.2",
        "rows": ROW_COUNT,
        "samples_per_row": SAMPLES_PER_ROW,
        "rows_0_30_role": "fixed chips 0..30",
        "row_31_role": "guard only; excluded from score",
        "first_row_us": ROW_ZERO_US,
        "row_period_us": ROW_PERIOD_US,
    }
    _need(isinstance(profile, dict), "fixed receiver profile is missing")
    for key, expected in expected_profile.items():
        _need(profile.get(key) == expected,
              f"receiver profile field {key} differs from fixed scoring inputs")

    source = plan.get("source_profile")
    _need(isinstance(source, dict) and source.get("code_bits") == CODE_BITS and
          source.get("symbols") == SCORED_ROWS,
          "source profile does not name the fixed 31-chip code")
    _need(len(schedule) == 24 and
          sum(row["condition"] == "bounded-active" for row in schedule) == 8,
          "schedule does not contain the fixed 24 captures and eight active rows")
    return schedule


def _direct_file(run_dir: Path, value: Any, label: str) -> Path:
    _need(isinstance(value, str) and value != "", f"{label} filename is missing")
    candidate = Path(value)
    _need(not candidate.is_absolute() and len(candidate.parts) == 1 and
          candidate.name == value and value not in {".", ".."},
          f"{label} must be a direct filename under the run directory")
    path = (run_dir / candidate).resolve()
    try:
        path.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise VerificationError(f"{label} escapes the run directory") from exc
    return path


def _manifest_file(record: dict[str, Any], artifact_key: str, field: str,
                   path: Path) -> dict[str, Any]:
    artifacts = record.get("artifacts")
    _need(isinstance(artifacts, dict), "run row has no artifact manifest")
    manifest = artifacts.get(artifact_key)
    _need(isinstance(manifest, dict), f"run artifact {artifact_key} is missing")
    data = path.read_bytes()
    _need(record.get(field) == path.name and manifest.get("file") == path.name and
          manifest.get("bytes") == len(data) and manifest.get("sha256") == _sha(data),
          f"run artifact manifest for {artifact_key} differs from file bytes")
    return {"bytes": len(data), "sha256": _sha(data)}


def _signed10(value: int) -> int:
    lane = value & 0x3FF
    return lane - 0x400 if lane & 0x200 else lane


def _decode_raw32(payload: bytes) -> list[float]:
    _need(len(payload) == PAYLOAD_BYTES,
          f"RAW32 payload must be exactly {PAYLOAD_BYTES} bytes")
    result: list[float] = []
    for row in range(ROW_COUNT):
        sum_squares = 0
        offset = row * SAMPLES_PER_ROW * 4
        for sample in range(SAMPLES_PER_ROW):
            word = struct.unpack_from("<I", payload, offset + sample * 4)[0]
            i_lane = _signed10(word)
            q_lane = _signed10(word >> 10)
            sum_squares += i_lane * i_lane + q_lane * q_lane
        result.append(math.sqrt(sum_squares / SAMPLES_PER_ROW) / 512.0)
    return result


def _fixed_correlation(row_q: list[float]) -> tuple[float | None, float | None]:
    _need(len(row_q) == ROW_COUNT, "scorer needs all 32 independently decoded rows")
    values = row_q[:SCORED_ROWS]  # row 31 is intentionally excluded here
    _need(all(math.isfinite(value) for value in values),
          "scored q rows contain a non-finite value")
    code = [int(bit) for bit in CODE_BITS]
    try:
        signed = statistics.correlation(values, code)
    except statistics.StatisticsError:
        signed = None
    return signed, None if signed is None else abs(signed)


def _metadata_rows(metadata: bytes, receipt: dict[str, Any], capture_id: str) -> list[dict[str, int]]:
    _need(len(metadata) == METADATA_BYTES,
          f"{capture_id} metadata must be exactly {METADATA_BYTES} bytes")
    decoded: list[dict[str, int]] = []
    previous_start = -1
    for row in range(ROW_COUNT):
        start_us, end_us, cycles, status, changed = struct.unpack_from(
            "<IIIII", metadata, row * 20)
        expected_start = ROW_ZERO_US + row * ROW_PERIOD_US
        lateness = start_us - expected_start
        _need(start_us > previous_start and 0 <= lateness <= MAX_LATENESS_US and
              start_us <= end_us and end_us - start_us < ROW_PERIOD_US and
              cycles > 0 and status == ROW_STATUS_OK and changed == SAMPLES_PER_ROW,
              f"{capture_id} metadata row {row} violates fixed count/status/timing rules")
        decoded.append({
            "row": row,
            "start_us": start_us,
            "expected_start_us": expected_start,
            "lateness_us": lateness,
            "elapsed_cycles": cycles,
            "status_word": status,
            "changed": changed,
            "capture_end_us": end_us,
        })
        previous_start = start_us
    _need(receipt.get("rows") == decoded,
          f"{capture_id} sidecar row summaries differ from metadata bytes")
    return decoded


def _check_receipt(payload: bytes, metadata: bytes, receipt_bytes: bytes,
                   payload_path: Path, metadata_path: Path,
                   receipt_path: Path, capture_id: str) -> dict[str, Any]:
    receipt = json.loads(receipt_bytes.decode("utf-8"), object_pairs_hook=_unique_object,
                         parse_constant=_bad_constant)
    _need(isinstance(receipt, dict), f"{capture_id} bank receipt must be an object")
    _need(receipt.get("schema") == BANK_SCHEMA and receipt.get("result") == "PASS" and
          receipt.get("error") is None and receipt.get("go_attempted") is True and
          receipt.get("radio_off_verified") is True,
          f"{capture_id} bank receipt does not report a completed radio-off capture")

    payload_sha = _sha(payload)
    metadata_sha = _sha(metadata)
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    metadata_crc = zlib.crc32(metadata) & 0xFFFFFFFF
    _need(receipt.get("payload_sha256") == payload_sha and
          receipt.get("metadata_sha256") == metadata_sha and
          receipt.get("payload_crc32_host") == f"{payload_crc:08X}" and
          receipt.get("metadata_crc32_host") == f"{metadata_crc:08X}",
          f"{capture_id} bank sidecar raw-byte hash or CRC differs")

    profile = receipt.get("bank_profile")
    expected_profile = {
        "version": "BANK32-0.1.2",
        "time_sync": True,
        "longcode_profile": True,
        "rows": ROW_COUNT,
        "samples_per_row": SAMPLES_PER_ROW,
        "metadata_bytes": METADATA_BYTES,
        "payload_bytes": PAYLOAD_BYTES,
        "first_us": ROW_ZERO_US,
        "period_us": ROW_PERIOD_US,
        "max_row_lateness_us": MAX_LATENESS_US,
    }
    _need(isinstance(profile, dict), f"{capture_id} bank profile is missing")
    for key, expected in expected_profile.items():
        _need(profile.get(key) == expected,
              f"{capture_id} bank profile {key} differs from the fixed format")

    initial = receipt.get("initial_info")
    final = receipt.get("final_info")
    _need(isinstance(initial, dict) and initial.get("chip") == "ESP8266EX" and
          initial.get("radio") == "off" and isinstance(final, dict) and
          final.get("chip") == "ESP8266EX" and final.get("radio") == "off",
          f"{capture_id} INFO receipts do not record ESP8266 radio-off state")

    ready = receipt.get("ready")
    start = receipt.get("start")
    data = receipt.get("data")
    end = receipt.get("end")
    _need(all(isinstance(item, dict) for item in (ready, start, data, end)),
          f"{capture_id} receipt lacks READY/START/DATA/END details")
    first_sequence = ready.get("first_seq")
    _need(isinstance(first_sequence, int) and not isinstance(first_sequence, bool) and
          1 <= first_sequence <= 0xFFFFFFFF and
          ready.get("rows") == ROW_COUNT and ready.get("samples") == SAMPLES_PER_ROW and
          start.get("first_seq") == first_sequence and start.get("rows") == ROW_COUNT and
          start.get("samples") == SAMPLES_PER_ROW and start.get("first_us") == ROW_ZERO_US and
          start.get("period_us") == ROW_PERIOD_US,
          f"{capture_id} READY/START counts or row schedule are invalid")
    _need(data.get("first_seq") == first_sequence and data.get("rows") == ROW_COUNT and
          data.get("samples") == SAMPLES_PER_ROW and
          data.get("metadata_bytes") == METADATA_BYTES and
          data.get("payload_bytes") == PAYLOAD_BYTES and
          data.get("metadata_crc32") == f"{metadata_crc:08X}" and
          data.get("payload_crc32") == f"{payload_crc:08X}",
          f"{capture_id} DATA summary differs from independently checked bytes")
    _need(end.get("rows") == ROW_COUNT and end.get("changed") == ROW_COUNT * SAMPLES_PER_ROW and
          end.get("outside") == 0 and end.get("guard") == 0 and end.get("radio_off") == 1 and
          end.get("missed_deadlines") == 0 and end.get("lease_ok") == 1,
          f"{capture_id} END completion gates do not pass")
    integrity = receipt.get("integrity")
    integrity_keys = ("metadata_crc32", "payload_crc32", "row_count", "row_status",
                      "changed_count", "prefill_marker", "schedule_lateness",
                      "firmware_end_gates")
    _need(isinstance(integrity, dict) and
          all(integrity.get(key) == "PASS" for key in integrity_keys),
          f"{capture_id} bank receipt has failed or missing integrity gates")
    rows = _metadata_rows(metadata, receipt, capture_id)

    # Ensure the archive does not still contain the sequence-dependent RAM prefill.
    for row in range(ROW_COUNT):
        seq = (first_sequence + row) & 0xFFFFFFFF
        seq = seq or 1
        marker = (PREFILL << 20) | (0x00050000 ^ ((seq & 0xFFF) << 4))
        for sample in range(SAMPLES_PER_ROW):
            word = struct.unpack_from("<I", payload,
                                      (row * SAMPLES_PER_ROW + sample) * 4)[0]
            _need(word != (marker ^ sample),
                  f"{capture_id} row {row} retains a prefill sample")

    files = receipt.get("files")
    _need(isinstance(files, dict), f"{capture_id} receipt file map is missing")
    for key, path in (("payload", payload_path), ("metadata", metadata_path),
                      ("receipt", receipt_path)):
        named = str(files.get(key, "")).replace("\\", "/").rsplit("/", 1)[-1]
        _need(named == path.name, f"{capture_id} receipt {key} filename differs")
    return {
        "payload_sha256": payload_sha,
        "metadata_sha256": metadata_sha,
        "bank_receipt_sha256": _sha(receipt_bytes),
        "first_sequence": first_sequence,
        "metadata_rows": rows,
    }


def _compare_capture(production: Any, schedule_row: dict[str, Any],
                     independent: dict[str, Any]) -> None:
    capture_id = schedule_row["capture_id"]
    _need(isinstance(production, dict), f"analysis row {capture_id} is missing")
    for key in ("capture_id", "sequence", "block", "receiver_alias", "condition"):
        _need(production.get(key) == schedule_row.get(key),
              f"analysis {capture_id} {key} differs from frozen schedule")
    _need(production.get("acquisition_integrity") == "PASS" and
          production.get("runner_row_result") == "PASS",
          f"production analysis does not mark {capture_id} acquisition complete")
    metric = production.get("metric")
    _need(isinstance(metric, dict), f"production analysis metric for {capture_id} is missing")
    signed = independent["signed_correlation"]
    absolute = independent["absolute_correlation"]
    _close(production.get("signed_correlation"), signed,
           f"production {capture_id} signed correlation")
    _close(production.get("absolute_correlation"), absolute,
           f"production {capture_id} absolute correlation")
    _close(metric.get("signed_correlation"), signed,
           f"production {capture_id} metric signed correlation")
    _close(metric.get("absolute_correlation"), absolute,
           f"production {capture_id} metric absolute correlation")

    above = absolute is not None and absolute >= THRESHOLD
    score_gate = ("NOT-SCORED" if absolute is None else
                  "ABOVE-THRESHOLD" if above else "AT-OR-BELOW-THRESHOLD")
    _need(production.get("above_fixed_threshold") is above and
          metric.get("threshold") == THRESHOLD and metric.get("score_gate") == score_gate and
          metric.get("code_bits") == CODE_BITS and metric.get("guard_row") == 31 and
          metric.get("guard_row_used") is False and
          metric.get("row_mapping") == "rows 0..30 map directly to chips 0..30; no alignment search",
          f"production {capture_id} threshold or fixed detector classification differs")
    _need(production.get("payload_sha256") == independent["payload_sha256"] and
          production.get("metadata_sha256") == independent["metadata_sha256"] and
          production.get("bank_receipt_sha256") == independent["bank_receipt_sha256"],
          f"production {capture_id} artifact hashes differ from archived bytes")


def _receiver_replay(schedule: list[dict[str, Any]],
                     captures: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    for receiver in RECEIVERS:
        selected = [row for row in schedule if row["receiver_alias"] == receiver]
        cells: dict[str, dict[str, Any]] = {}
        for condition in CONDITIONS:
            condition_rows = [row for row in selected if row["condition"] == condition]
            scores = [captures[row["capture_id"]]["absolute_correlation"]
                      for row in condition_rows]
            all_active = (len(scores) == 4 and all(
                isinstance(score, (int, float)) and not isinstance(score, bool) and
                score >= THRESHOLD for score in scores))
            all_below = (len(scores) == 4 and all(
                isinstance(score, (int, float)) and not isinstance(score, bool) and
                score < THRESHOLD for score in scores))
            cells[condition] = {
                "condition": condition,
                "count": len(scores),
                "scores_absolute_correlation": scores,
                "all_above_or_equal_threshold": all_active,
                "all_below_threshold": all_below,
            }
        active_pass = cells["bounded-active"]["all_above_or_equal_threshold"]
        controls_pass = (cells["source-off"]["all_below_threshold"] and
                         cells["arm-only"]["all_below_threshold"])
        results[receiver] = {
            "result": "PASS" if active_pass and controls_pass else "FAIL",
            "bank_count": 12,
            "condition_cells": cells,
            "bounded_active_all_detected": active_pass,
            "source_off_and_arm_only_all_below_threshold": controls_pass,
            "pooled_with_other_receiver": False,
        }
    return results


def _compare_receiver_results(observed: Any,
                              expected: dict[str, dict[str, Any]]) -> None:
    _need(isinstance(observed, dict) and set(observed) == set(RECEIVERS),
          "production receiver classifications are incomplete")
    for receiver, replay in expected.items():
        actual = observed.get(receiver)
        _need(isinstance(actual, dict), f"production receiver {receiver} classification is missing")
        for key in ("result", "bank_count", "bounded_active_all_detected",
                    "source_off_and_arm_only_all_below_threshold", "pooled_with_other_receiver"):
            _need(actual.get(key) == replay[key],
                  f"production receiver {receiver} {key} differs from score replay")
        actual_cells = actual.get("condition_cells")
        _need(isinstance(actual_cells, dict) and set(actual_cells) == set(CONDITIONS),
              f"production receiver {receiver} condition classifications are incomplete")
        for condition, expected_cell in replay["condition_cells"].items():
            actual_cell = actual_cells[condition]
            _need(isinstance(actual_cell, dict),
                  f"production receiver {receiver} {condition} cell is missing")
            for key in ("condition", "count", "all_above_or_equal_threshold", "all_below_threshold"):
                _need(actual_cell.get(key) == expected_cell[key],
                      f"production {receiver}/{condition} {key} differs from score replay")
            actual_scores = actual_cell.get("scores_absolute_correlation")
            expected_scores = expected_cell["scores_absolute_correlation"]
            _need(isinstance(actual_scores, list) and len(actual_scores) == len(expected_scores),
                  f"production {receiver}/{condition} score list length differs")
            for index, (actual_score, expected_score) in enumerate(zip(actual_scores, expected_scores)):
                _close(actual_score, expected_score,
                       f"production {receiver}/{condition} score {index}")


def verify_campaign(plan_path: Path, run_path: Path,
                    analysis_path: Path) -> dict[str, Any]:
    """Replay and compare the named campaign files; raise on any discrepancy."""
    plan_path = plan_path.resolve()
    run_path = run_path.resolve()
    analysis_path = analysis_path.resolve()
    plan_bytes = plan_path.read_bytes()
    run_bytes = run_path.read_bytes()
    analysis_bytes = analysis_path.read_bytes()
    plan = _json(plan_path, "preregistration")
    run = _json(run_path, "run receipt")
    analysis = _json(analysis_path, "production analysis")
    schedule = _validate_plan(plan)
    plan_sha = _sha(plan_bytes)
    run_sha = _sha(run_bytes)

    _need(run.get("schema") == RUN_SCHEMA and
          run.get("preregistration_sha256") == plan_sha and
          run.get("schedule") == schedule and run.get("result") == "PASS",
          "run receipt does not bind the frozen schedule and exact plan bytes")
    _need(analysis.get("schema") == ANALYSIS_SCHEMA and
          analysis.get("preregistration_sha256") == plan_sha and
          analysis.get("run_sha256") == run_sha and
          analysis.get("threshold") == THRESHOLD,
          "production analysis does not bind the input plan/run hashes and threshold")
    fixed = analysis.get("fixed_detector")
    _need(isinstance(fixed, dict) and
          fixed.get("statistic") == "absolute Pearson correlation" and
          fixed.get("rows_scored") == "0..30" and
          fixed.get("row_mapping") == "row 0 to chip 0; no alignment search" and
          fixed.get("row_31") == "guard only; excluded" and
          fixed.get("same_detector_all_conditions") is True,
          "production analysis detector definition differs from fixed detector")

    production_rows = analysis.get("per_capture")
    records = run.get("banks")
    _need(isinstance(production_rows, list) and len(production_rows) == len(schedule),
          "analysis must contain one score row for every scheduled capture")
    _need(isinstance(records, list) and len(records) == len(schedule),
          "run receipt must contain all 24 scheduled bank records")

    run_dir = run_path.parent.resolve()
    captures: dict[str, dict[str, Any]] = {}
    for expected, record, production in zip(schedule, records, production_rows):
        capture_id = expected["capture_id"]
        _need(isinstance(record, dict), f"run row {capture_id} must be an object")
        for key in ("sequence", "block", "receiver_alias", "condition", "capture_id"):
            _need(record.get(key) == expected.get(key),
                  f"run record {capture_id} {key} differs from frozen schedule")
        _need(record.get("result") == "PASS" and record.get("capture_result") == "PASS",
              f"run record {capture_id} is not a completed capture")

        payload_path = _direct_file(run_dir, record.get("payload_file"), "payload")
        metadata_path = _direct_file(run_dir, record.get("metadata_file"), "metadata")
        receipt_path = _direct_file(run_dir, record.get("bank_receipt_file"), "bank receipt")
        source_path = _direct_file(run_dir, record.get("source_state_file"), "source-state receipt")
        hashes = {
            "payload": _manifest_file(record, "payload", "payload_file", payload_path),
            "metadata": _manifest_file(record, "metadata", "metadata_file", metadata_path),
            "bank_receipt": _manifest_file(record, "bank_receipt", "bank_receipt_file", receipt_path),
            # Only byte identity is checked for this file; its event acknowledgments are out of scope.
            "source_state": _manifest_file(record, "source_state", "source_state_file", source_path),
        }
        payload = payload_path.read_bytes()
        metadata = metadata_path.read_bytes()
        receipt_bytes = receipt_path.read_bytes()
        raw = _check_receipt(payload, metadata, receipt_bytes,
                             payload_path, metadata_path, receipt_path, capture_id)
        row_q = _decode_raw32(payload)
        signed, absolute = _fixed_correlation(row_q)
        independent = {
            **raw,
            "row_q_signed10": row_q,
            "signed_correlation": signed,
            "absolute_correlation": absolute,
        }
        _compare_capture(production, expected, independent)
        _need(production.get("source_state_sha256") == hashes["source_state"]["sha256"],
              f"analysis {capture_id} source-state file hash differs")
        captures[capture_id] = independent

    receiver_results = _receiver_replay(schedule, captures)
    _compare_receiver_results(analysis.get("receiver_results"), receiver_results)
    any_receiver_fail = any(item["result"] == "FAIL" for item in receiver_results.values())
    if any_receiver_fail:
        _need(analysis.get("scientific_score_gate") == "FAIL" and
              analysis.get("result") == "FAIL",
              "campaign reports PASS despite a receiver failing the fixed score rule")

    observed_campaign_result = analysis.get("result")
    _need(observed_campaign_result in {"PASS", "FAIL", "INCONCLUSIVE"},
          "production campaign result has an unknown disposition")
    return {
        "schema": SCHEMA,
        "result": "PASS",
        "verifier_result": "PASS",
        "campaign_result": observed_campaign_result,
        "scientific_score_gate": analysis.get("scientific_score_gate"),
        "source_association_reported_by_production": analysis.get("source_association"),
        "result_semantics": (
            "Verifier PASS means archived raw32/metadata integrity, independent fixed-score "
            "replay, and production score/classification agreement passed. The campaign_result "
            "is reported separately and remains the production campaign disposition."),
        "verification_scope": (
            "frozen schedule and artifact hashes; RAW32 and metadata byte checks; signed-10 "
            "q replay for all 32 rows; Pearson scores on rows 0..30 only; comparison with "
            "production capture and receiver score classifications"),
        "not_independently_verified": [
            "source-event acknowledgments and eligibility evidence",
            "source association beyond score replay",
            "restoration, image readback, and final board radio-off receipts",
        ],
        "campaign_gate_relationship": (
            "Offline replay PASS does not override the campaign scientific result, source "
            "gates, or restoration gates."),
        "code_bits": CODE_BITS,
        "threshold": THRESHOLD,
        "score_tolerance": SCORE_TOLERANCE,
        "plan_sha256": plan_sha,
        "run_sha256": run_sha,
        "analysis_sha256": _sha(analysis_bytes),
        "captures_replayed": len(captures),
        "capture_scores": [
            {
                "capture_id": row["capture_id"],
                "receiver_alias": row["receiver_alias"],
                "condition": row["condition"],
                "payload_sha256": captures[row["capture_id"]]["payload_sha256"],
                "metadata_sha256": captures[row["capture_id"]]["metadata_sha256"],
                "q_signed10_by_row": captures[row["capture_id"]]["row_q_signed10"],
                "signed_correlation": captures[row["capture_id"]]["signed_correlation"],
                "absolute_correlation": captures[row["capture_id"]]["absolute_correlation"],
                "above_threshold": (
                    captures[row["capture_id"]]["absolute_correlation"] is not None and
                    captures[row["capture_id"]]["absolute_correlation"] >= THRESHOLD),
            }
            for row in schedule
        ],
        "receiver_score_replay": receiver_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = verify_campaign(args.plan, args.run, args.analysis)
    except (OSError, UnicodeError, json.JSONDecodeError, VerificationError,
            statistics.StatisticsError, ValueError, struct.error) as exc:
        report = {
            "schema": SCHEMA,
            "result": "FAIL",
            "verifier_result": "FAIL",
            "campaign_result": "UNVERIFIED",
            "errors": [{"type": type(exc).__name__, "error": str(exc)}],
        }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("verifier_result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
