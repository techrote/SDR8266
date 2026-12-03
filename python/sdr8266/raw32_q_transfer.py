"""Fixed whole-bank q-transfer screen for sparse BANK32 acquisitions.

This module applies the existing TX021 signed-10-bit q metric to exactly one
complete 2,048-word BANK32 record.  It deliberately does not classify rows,
short windows, pooled receivers, or partial captures.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from typing import Any

from .tx021_reference import analyze_raw32_bytes

SCHEMA = "sdr8266-raw32-q-transfer-analysis/1"
SAMPLES_PER_BANK = 2048
BANK_WORDS = SAMPLES_PER_BANK
Q_THRESHOLD = 0.16
RECEIVERS = ("A", "C")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
SCHEDULE_FIELDS = (
    "sequence", "block", "position_in_block", "receiver_alias", "condition",
)
RESULT_FIELDS = (*SCHEDULE_FIELDS, "sample_count", "q_rms")
MAX_Q_RMS = math.sqrt(2.0) * 511.0 / 512.0


class QTransferError(ValueError):
    """The frozen sparse BANK32 q-transfer input is invalid."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise QTransferError(message)


def _valid_seed(seed: Any) -> int:
    _require(isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0,
             "schedule seed must be a nonnegative integer")
    return seed


def make_schedule(seed: int) -> list[dict[str, Any]]:
    """Return 24 seeded rows: four blocks × two receivers × three conditions.

    Each six-row block contains every receiver/condition cell exactly once.
    The six cells are shuffled independently per block.  Receiver identity is
    interleaved across block boundaries where possible to avoid mechanically
    clustering one receiver at the end and beginning of adjacent blocks.
    """
    rng = random.Random(_valid_seed(seed))
    schedule: list[dict[str, Any]] = []
    previous_receiver: str | None = None
    for block_number in range(1, 5):
        cells = [
            {"receiver_alias": receiver, "condition": condition}
            for receiver in RECEIVERS
            for condition in CONDITIONS
        ]
        rng.shuffle(cells)
        if previous_receiver is not None and cells[0]["receiver_alias"] == previous_receiver:
            swap_index = next(
                (index for index, row in enumerate(cells[1:], start=1)
                 if row["receiver_alias"] != previous_receiver),
                None,
            )
            if swap_index is not None:
                cells[0], cells[swap_index] = cells[swap_index], cells[0]
        for position, cell in enumerate(cells, start=1):
            schedule.append({
                "sequence": len(schedule) + 1,
                "block": block_number,
                "position_in_block": position,
                **cell,
            })
        previous_receiver = cells[-1]["receiver_alias"]
    return schedule


def _validate_schedule_shape(schedule: Any) -> list[Mapping[str, Any]]:
    _require(isinstance(schedule, list) and len(schedule) == 24,
             "schedule must contain exactly 24 rows")
    rows: list[Mapping[str, Any]] = []
    seen_sequences: set[int] = set()
    for expected_sequence, raw in enumerate(schedule, start=1):
        _require(isinstance(raw, Mapping), "every schedule row must be an object")
        row = raw
        sequence = row.get("sequence")
        _require(isinstance(sequence, int) and not isinstance(sequence, bool),
                 "schedule sequence must be an integer")
        _require(sequence == expected_sequence and sequence not in seen_sequences,
                 "schedule sequence must be unique and ordered from 1 through 24")
        seen_sequences.add(sequence)
        block = row.get("block")
        position = row.get("position_in_block")
        _require(isinstance(block, int) and not isinstance(block, bool) and
                 isinstance(position, int) and not isinstance(position, bool),
                 "schedule block and position must be integers")
        _require(block == ((sequence - 1) // 6) + 1 and
                 position == ((sequence - 1) % 6) + 1,
                 "schedule block/position do not match the fixed six-row blocks")
        _require(row.get("receiver_alias") in RECEIVERS,
                 "schedule receiver must be A or C")
        _require(row.get("condition") in CONDITIONS,
                 "schedule condition is not one of the fixed controls/active state")
        rows.append(row)

    for block_number in range(1, 5):
        block_rows = [row for row in rows if row["block"] == block_number]
        observed = [(row["receiver_alias"], row["condition"]) for row in block_rows]
        expected = {(receiver, condition)
                    for receiver in RECEIVERS for condition in CONDITIONS}
        _require(len(block_rows) == 6 and len(set(observed)) == 6 and
                 set(observed) == expected,
                 f"block {block_number} must contain each receiver/condition cell once")
    return rows


def validate_schedule(schedule: Any, seed: int) -> None:
    """Check schedule rows against the exact seeded generator output.

    Extra provenance fields are permitted because preregistrations may bind
    device fingerprints and firmware artifacts alongside these method fields.
    """
    expected = make_schedule(seed)
    actual = _validate_schedule_shape(schedule)
    for index, (got, want) in enumerate(zip(actual, expected, strict=True), start=1):
        for field in SCHEDULE_FIELDS:
            _require(got.get(field) == want[field],
                     f"schedule row {index} field {field} differs from seeded order")


def q_from_payload(payload: bytes) -> float:
    """Compute TX021 q over a complete 2,048-word little-endian RAW32 bank."""
    _require(isinstance(payload, bytes), "RAW32 payload must be bytes")
    _require(len(payload) == SAMPLES_PER_BANK * 4,
             "q-transfer payload must contain exactly 8,192 bytes (2,048 words)")
    return float(analyze_raw32_bytes(payload, sample_count=SAMPLES_PER_BANK)["q_rms"])


def _validate_q_value(value: Any) -> float:
    _require(isinstance(value, (int, float)) and not isinstance(value, bool),
             "q_rms must be a finite nonnegative number")
    q_value = float(value)
    _require(math.isfinite(q_value) and q_value >= 0.0 and q_value <= MAX_Q_RMS,
             "q_rms must be finite and within the signed-10-bit RAW32 range")
    return q_value


def classify_q(q_value: float, condition: str) -> str:
    """Apply the frozen threshold to one complete-bank q value."""
    _require(condition in CONDITIONS, "unknown q-transfer condition")
    q = _validate_q_value(q_value)
    if condition == "bounded-active":
        return "PASS" if q > Q_THRESHOLD else "FAIL"
    return "PASS" if q <= Q_THRESHOLD else "FAIL"


def _row_identity(raw: Any, expected: Mapping[str, Any], row_number: int) -> dict[str, Any]:
    _require(isinstance(raw, Mapping), f"bank result {row_number} must be an object")
    for field in SCHEDULE_FIELDS:
        _require(raw.get(field) == expected[field],
                 f"bank result {row_number} differs from frozen schedule field {field}")
    sample_count = raw.get("sample_count")
    _require(isinstance(sample_count, int) and not isinstance(sample_count, bool) and
             sample_count == SAMPLES_PER_BANK,
             f"bank result {row_number} must score the complete 2,048-word bank")
    q_value = _validate_q_value(raw.get("q_rms"))
    condition = str(expected["condition"])
    return {
        **{field: expected[field] for field in SCHEDULE_FIELDS},
        "sample_count": SAMPLES_PER_BANK,
        "q_rms": q_value,
        "classification": classify_q(q_value, condition),
        "metric_scope": "complete-2048-word-bank",
    }


def _disposition_for_receiver(
    receiver: str, rows: list[dict[str, Any]],
) -> dict[str, Any]:
    receiver_rows = [row for row in rows if row["receiver_alias"] == receiver]
    active = [row for row in receiver_rows if row["condition"] == "bounded-active"]
    controls = [row for row in receiver_rows if row["condition"] != "bounded-active"]
    active_pass = sum(row["classification"] == "PASS" for row in active)
    control_pass = sum(row["classification"] == "PASS" for row in controls)
    receiver_complete = (len(active) == 4 and len(controls) == 8)
    result = (
        "INCOMPLETE" if not receiver_complete else
        "PASS" if active_pass == 4 and control_pass == 8 else
        "FAIL"
    )
    return {
        "receiver_alias": receiver,
        "result": result,
        "complete": receiver_complete,
        "active_banks_above_threshold": active_pass,
        "active_banks_required": 4,
        "control_banks_at_or_below_threshold": control_pass,
        "control_banks_required": 8,
        "active_counterexamples": [row["sequence"] for row in active
                                    if row["classification"] != "PASS"],
        "control_counterexamples": [row["sequence"] for row in controls
                                     if row["classification"] != "PASS"],
    }


def analyze_q_transfer(
    rows: Sequence[Mapping[str, Any]], *,
    schedule: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Classify complete-bank q values with separate per-receiver gates.

    A short list returns `INCOMPLETE` overall. Each receiver disposition is
    computed only from that receiver's complete 12-bank schedule; an incomplete
    receiver cannot pass. When a preregistered schedule is supplied, each
    measured row is bound to it by sequence and all frozen schedule fields.
    Without it, the observed randomized block balance is validated directly.
    """
    _require(isinstance(rows, Sequence) and not isinstance(rows, (str, bytes)),
             "bank results must be a sequence")
    _require(len(rows) <= 24, "bank results cannot exceed the 24 scheduled records")

    if schedule is None:
        expected_by_sequence: dict[int, Mapping[str, Any]] = {}
        observed_cells_by_block: dict[int, list[tuple[str, str]]] = {
            block: [] for block in range(1, 5)
        }
    else:
        expected_schedule = _validate_schedule_shape(list(schedule))
        expected_by_sequence = {row["sequence"]: row for row in expected_schedule}
        observed_cells_by_block = {block: [] for block in range(1, 5)}

    observed_by_sequence: dict[int, Mapping[str, Any]] = {}
    for row_number, raw in enumerate(rows, start=1):
        _require(isinstance(raw, Mapping), f"bank result {row_number} must be an object")
        sequence = raw.get("sequence")
        _require(isinstance(sequence, int) and not isinstance(sequence, bool) and
                 (sequence in expected_by_sequence if schedule is not None
                  else 1 <= sequence <= 24),
                 f"bank result {row_number} has an invalid sequence")
        _require(sequence not in observed_by_sequence,
                 f"duplicate bank result sequence {sequence}; replacements are not allowed")
        observed_by_sequence[sequence] = raw
        if schedule is None:
            expected_block = ((sequence - 1) // 6) + 1
            expected_position = ((sequence - 1) % 6) + 1
            block = raw.get("block")
            position = raw.get("position_in_block")
            receiver = raw.get("receiver_alias")
            condition = raw.get("condition")
            _require(isinstance(block, int) and not isinstance(block, bool) and
                     isinstance(position, int) and not isinstance(position, bool) and
                     block == expected_block and position == expected_position,
                     f"bank result {row_number} block/position differ from its sequence")
            _require(receiver in RECEIVERS and condition in CONDITIONS,
                     f"bank result {row_number} has an invalid receiver or condition")
            observed_cells_by_block[expected_block].append((receiver, condition))
            expected_by_sequence[sequence] = {
                field: raw[field] for field in SCHEDULE_FIELDS
            }

    if schedule is None:
        expected_cells = {(receiver, condition)
                          for receiver in RECEIVERS for condition in CONDITIONS}
        for block_number, observed_cells in observed_cells_by_block.items():
            _require(len(observed_cells) == len(set(observed_cells)),
                     f"block {block_number} repeats a receiver/condition cell")
            if len(observed_cells) == 6:
                _require(set(observed_cells) == expected_cells,
                         f"block {block_number} does not contain every fixed cell")

    classifications: list[dict[str, Any]] = []
    for sequence in sorted(observed_by_sequence):
        expected = expected_by_sequence[sequence]
        try:
            classifications.append(
                _row_identity(observed_by_sequence[sequence], expected, sequence))
        except QTransferError:
            raise
    missing = [sequence for sequence in range(1, 25)
               if sequence not in observed_by_sequence]
    complete = not missing and len(classifications) == 24
    dispositions = {
        receiver: _disposition_for_receiver(receiver, classifications)
        for receiver in RECEIVERS
    }
    result = "PASS" if complete and all(
        disposition["result"] == "PASS" for disposition in dispositions.values()
    ) else ("INCOMPLETE" if not complete else "FAIL")
    return {
        "schema": SCHEMA,
        "result": result,
        "measurement_result": result,
        "q_transfer_gate": result,
        "metric": "TX021 signed-10-bit q RMS over one complete RAW32 record",
        "metric_scope": "complete-2048-word-bank-only",
        "sample_count_required": SAMPLES_PER_BANK,
        "threshold": Q_THRESHOLD,
        "rules": {
            "bounded-active": f"q_rms > {Q_THRESHOLD}",
            "source-off": f"q_rms <= {Q_THRESHOLD}",
            "arm-only": f"q_rms <= {Q_THRESHOLD}",
        },
        "scheduled_bank_count": 24,
        "observed_bank_count": len(classifications),
        "missing_sequences": missing,
        "replacement_or_pooling": "NOT-ALLOWED",
        "per_capture_classifications": classifications,
        "receiver_dispositions": dispositions,
        "limitations": [
            "A passing screen transfers only the whole-bank code-domain q classifier to BANK32.",
            "No row-level q threshold, row-to-RF alignment, calibrated RF amplitude, or sample-rate claim is made.",
            "ARM-only is PHY-prepared and gate-off; it is not verified RF-off.",
        ],
    }


def analyze_run(plan: Mapping[str, Any], run: Mapping[str, Any]) -> dict[str, Any]:
    """Analyze runner q values against the immutable preregistered schedule.

    Acquisition integrity and TX lifecycle gates remain separate runner gates;
    this function reports the measurement threshold disposition only.
    """
    _require(isinstance(plan, Mapping) and isinstance(run, Mapping),
             "plan and run must be objects")
    seed = _valid_seed(plan.get("schedule_seed"))
    schedule = plan.get("schedule")
    validate_schedule(schedule, seed)
    bank_results = run.get("bank_results", [])
    _require(isinstance(bank_results, Sequence) and
             not isinstance(bank_results, (str, bytes)),
             "run must contain a bank_results sequence")
    return analyze_q_transfer(bank_results, schedule=schedule)


__all__ = [
    "BANK_WORDS", "CONDITIONS", "MAX_Q_RMS", "Q_THRESHOLD", "QTransferError",
    "RECEIVERS", "RESULT_FIELDS", "SAMPLES_PER_BANK", "SCHEMA",
    "SCHEDULE_FIELDS", "analyze_q_transfer", "analyze_run", "classify_q",
    "make_schedule", "q_from_payload", "validate_schedule",
]
