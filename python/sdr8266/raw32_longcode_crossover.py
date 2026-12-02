"""Versioned schedule and operator gate for a BANK32 receiver-position crossover.

This module is deliberately hardware-independent. It freezes the planned
receiver/position assignments and provides a prompt gate that a physical runner
must call after independently verifying all three boards are radio-off.
"""

from __future__ import annotations

import itertools
import math
import random
from collections import Counter
from collections.abc import Callable, Mapping
from typing import Any

from .raw32_longcode_bank import CORRELATION_THRESHOLD

CROSSOVER_SCHEMA = "sdr8266-raw32-longcode-crossover/2"
POSITION_SCHEMA = "sdr8266-raw32-position-record/1"
RECEIVERS = ("A", "C")
POSITIONS = ("P1", "P2")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
BLOCK_COUNT = 8
CAPTURE_COUNT = 48
ACTIVE_EVENT_COUNT = 16
ACTIVE_DURATION_MS = 3_100
COMMAND_DURATION_CAP_MS = ACTIVE_EVENT_COUNT * ACTIVE_DURATION_MS


def expected_schedule(seed: int) -> list[dict[str, Any]]:
    """Return an eight-block, temporally stratified randomized assignment.

    Each four-block half contains two of each A/C position assignment, no
    assignment occurs more than twice consecutively, and strict alternation is
    excluded. This preserves balance while avoiding a fixed odd/even link
    between receiver position and block order. Within each block, condition
    order and receiver order are independently shuffled.
    """
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**64:
        raise ValueError("schedule seed must be an unsigned 64-bit integer")
    rng = random.Random(seed)
    assignments = _seeded_assignment_order(rng)
    result: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCK_COUNT + 1):
        swapped = assignments[block - 1]
        assignment = {"A": "P2", "C": "P1"} if swapped else {"A": "P1", "C": "P2"}
        assignment_id = "A-P2_C-P1" if swapped else "A-P1_C-P2"
        condition_order = list(CONDITIONS)
        rng.shuffle(condition_order)
        for condition in condition_order:
            receiver_order = list(RECEIVERS)
            rng.shuffle(receiver_order)
            for receiver in receiver_order:
                sequence += 1
                result.append({
                    "sequence": sequence,
                    "block": block,
                    "position_assignment_id": assignment_id,
                    "receiver_alias": receiver,
                    "receiver_position": assignment[receiver],
                    "condition": condition,
                    "capture_id": f"CX{sequence:02d}",
                    "row_mapping": "row 0..30 to code chip 0..30; row 31 guard",
                })
    validate_schedule(result, seed)
    return result


def validate_schedule(schedule: Any, seed: int) -> None:
    expected = _expected_schedule_unchecked(seed)
    if schedule != expected:
        raise ValueError("schedule differs from the deterministic 8-block crossover seed")
    if len(schedule) != CAPTURE_COUNT:
        raise ValueError("crossover schedule must contain exactly 48 banks")
    active = [row for row in schedule if row["condition"] == "bounded-active"]
    if len(active) != ACTIVE_EVENT_COUNT:
        raise ValueError("crossover schedule must contain exactly 16 active events")
    cells = Counter((row["receiver_alias"], row["receiver_position"], row["condition"])
                    for row in schedule)
    for receiver in RECEIVERS:
        for position in POSITIONS:
            for condition in CONDITIONS:
                if cells[(receiver, position, condition)] != 4:
                    raise ValueError("each receiver-position-condition cell must contain four banks")
    for block in range(1, BLOCK_COUNT + 1):
        rows = [row for row in schedule if row["block"] == block]
        if len(rows) != 6 or {(row["receiver_alias"], row["condition"]) for row in rows} != {
                (receiver, condition) for receiver in RECEIVERS for condition in CONDITIONS}:
            raise ValueError("each block must contain all six receiver-condition cells")
        assignments = {(row["position_assignment_id"], row["receiver_position"])
                       for row in rows}
        if len({row["position_assignment_id"] for row in rows}) != 1 or len(assignments) != 2:
            raise ValueError("each block must use one complete A/C position assignment")
    block_assignments = [
        next(row["position_assignment_id"] for row in schedule if row["block"] == block)
        for block in range(1, BLOCK_COUNT + 1)
    ]
    for start in (0, 4):
        if Counter(block_assignments[start:start + 4]) != Counter({
                "A-P1_C-P2": 2, "A-P2_C-P1": 2}):
            raise ValueError("each four-block half must contain two of each position assignment")
    assignment_bits = [value == "A-P2_C-P1" for value in block_assignments]
    if any(assignment_bits[i] == assignment_bits[i + 1] == assignment_bits[i + 2]
           for i in range(len(assignment_bits) - 2)):
        raise ValueError("a position assignment may not occur more than twice consecutively")
    if all(left != right for left, right in zip(assignment_bits, assignment_bits[1:])):
        raise ValueError("strict alternation is excluded from the randomized block schedule")


def _seeded_assignment_order(rng: random.Random) -> list[bool]:
    """Choose uniformly from balanced orders that avoid temporal aliasing."""
    halves = [items for items in itertools.product((False, True), repeat=4)
              if sum(items) == 2]
    candidates = [first + second for first in halves for second in halves]
    candidates = [items for items in candidates
                  if not any(items[i] == items[i + 1] == items[i + 2]
                             for i in range(BLOCK_COUNT - 2))]
    candidates = [items for items in candidates
                  if not all(left != right for left, right in zip(items, items[1:]))]
    if not candidates:
        raise AssertionError("no admissible stratified assignment order")
    return list(rng.choice(candidates))


def _expected_schedule_unchecked(seed: int) -> list[dict[str, Any]]:
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**64:
        raise ValueError("schedule seed must be an unsigned 64-bit integer")
    rng = random.Random(seed)
    assignments = _seeded_assignment_order(rng)
    result: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCK_COUNT + 1):
        swapped = assignments[block - 1]
        assignment = {"A": "P2", "C": "P1"} if swapped else {"A": "P1", "C": "P2"}
        assignment_id = "A-P2_C-P1" if swapped else "A-P1_C-P2"
        conditions = list(CONDITIONS)
        rng.shuffle(conditions)
        for condition in conditions:
            receivers = list(RECEIVERS)
            rng.shuffle(receivers)
            for receiver in receivers:
                sequence += 1
                result.append({
                    "sequence": sequence,
                    "block": block,
                    "position_assignment_id": assignment_id,
                    "receiver_alias": receiver,
                    "receiver_position": assignment[receiver],
                    "condition": condition,
                    "capture_id": f"CX{sequence:02d}",
                    "row_mapping": "row 0..30 to code chip 0..30; row 31 guard",
                })
    return result


def validate_position_geometry(value: Any) -> dict[str, dict[str, Any]]:
    """Validate operator-recorded P1/P2 locations relative to fixed Board B.

    Bearings and receiver orientation are degrees clockwise from a marked
    reference. Cable routing is a descriptive, human-readable record. This is
    placement metadata, not an RF propagation or power calibration.
    """
    if not isinstance(value, Mapping) or set(value) != set(POSITIONS):
        raise ValueError("position geometry must define exactly P1 and P2")
    normalized: dict[str, dict[str, Any]] = {}
    for position in POSITIONS:
        item = value[position]
        if not isinstance(item, Mapping):
            raise ValueError(f"{position} geometry must be an object")
        required = {"distance_cm_from_B", "bearing_deg_from_B", "height_cm",
                    "orientation_deg", "cable_route"}
        if set(item) != required:
            raise ValueError(f"{position} must record distance, bearing, height, orientation, cable_route")
        numbers: dict[str, float] = {}
        for field in ("distance_cm_from_B", "bearing_deg_from_B", "height_cm", "orientation_deg"):
            raw = item[field]
            if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
                raise ValueError(f"{position}.{field} must be a finite number")
            numbers[field] = float(raw)
        if numbers["distance_cm_from_B"] <= 0 or numbers["height_cm"] < 0:
            raise ValueError(f"{position} distance must be positive and height nonnegative")
        if not 0 <= numbers["bearing_deg_from_B"] < 360:
            raise ValueError(f"{position} bearing must be in [0, 360)")
        if not 0 <= numbers["orientation_deg"] < 360:
            raise ValueError(f"{position} orientation must be in [0, 360)")
        route = item["cable_route"]
        if not isinstance(route, str) or not route.strip():
            raise ValueError(f"{position}.cable_route must be a non-empty description")
        normalized[position] = {**numbers, "cable_route": route.strip()}
    if tuple(normalized["P1"][key] for key in
             ("distance_cm_from_B", "bearing_deg_from_B", "height_cm")) == tuple(
                 normalized["P2"][key] for key in
                 ("distance_cm_from_B", "bearing_deg_from_B", "height_cm")):
        raise ValueError("P1 and P2 must be distinct recorded positions")
    return normalized


def assignment_for_block(schedule: list[dict[str, Any]], block: int) -> dict[str, Any]:
    if not isinstance(block, int) or isinstance(block, bool) or not 1 <= block <= BLOCK_COUNT:
        raise ValueError("block must be in 1..8")
    rows = [row for row in schedule if row.get("block") == block]
    if len(rows) != 6 or len({row.get("position_assignment_id") for row in rows}) != 1:
        raise ValueError("schedule has no unambiguous complete assignment for this block")
    assignment = {row["receiver_alias"]: row["receiver_position"] for row in rows}
    if set(assignment) != set(RECEIVERS) or set(assignment.values()) != set(POSITIONS):
        raise ValueError("block assignment does not cross A and C through P1/P2")
    return {"block": block, "position_assignment_id": rows[0]["position_assignment_id"],
            "receiver_positions": assignment}


def confirmation_token(assignment: Mapping[str, Any]) -> str:
    positions = assignment.get("receiver_positions", {})
    if (positions.get("A"), positions.get("C")) not in (("P1", "P2"), ("P2", "P1")):
        raise ValueError("confirmation requires a crossed A/C assignment")
    block = assignment.get("block")
    if not isinstance(block, int) or isinstance(block, bool) or not 1 <= block <= BLOCK_COUNT:
        raise ValueError("confirmation requires block number in 1..8")
    return (f"CONFIRM-BLOCK-{block:02d}-A@{positions['A']}-C@{positions['C']}-"
            "RADIOS-OFF")


def confirm_block_positions(
        assignment: Mapping[str, Any], *,
        position_geometry: Mapping[str, Any],
        all_radios_off: Callable[[], bool],
        input_fn: Callable[[str], str] = input) -> dict[str, Any]:
    """Prompt for placement only while off, then recheck off before recording.

    The supplied callback must perform an identity-bound live OFF check on A,
    B, and C each time it is called. No device commands or RF operation occur
    in this module. The returned record makes the human acknowledgment explicit.
    """
    geometry = validate_position_geometry(position_geometry)
    before = all_radios_off()
    if before is not True:
        raise RuntimeError("all three boards must be identity-verified radio-off before moving receivers")
    token = confirmation_token(assignment)
    entered = input_fn(
        f"Place A@{assignment['receiver_positions']['A']} and "
        f"C@{assignment['receiver_positions']['C']} using frozen P1/P2 marks; "
        f"keep B fixed. Type {token}: ")
    if entered.strip() != token:
        raise PermissionError("block assignment confirmation did not match the frozen assignment")
    after = all_radios_off()
    if after is not True:
        raise RuntimeError("radio-off state did not remain verified after the placement confirmation")
    return {
        "schema": POSITION_SCHEMA,
        "block": assignment["block"],
        "position_assignment_id": assignment["position_assignment_id"],
        "receiver_positions": dict(assignment["receiver_positions"]),
        "operator_typed_confirmation": entered.strip(),
        "all_radios_off_before_and_after": True,
        "position_geometry": geometry,
        "position_measurement_scope": "operator-recorded relative geometry; no RF calibration",
    }


class PositionConfirmationSequence:
    """Enforce sequential per-block placement acknowledgments for one run."""

    def __init__(self, schedule: list[dict[str, Any]], seed: int,
                 position_geometry: Mapping[str, Any]):
        validate_schedule(schedule, seed)
        self._schedule = schedule
        self._geometry = validate_position_geometry(position_geometry)
        self._next_block = 1

    def confirm_next_block(self, block: int, *, all_radios_off: Callable[[], bool],
                           input_fn: Callable[[str], str] = input) -> dict[str, Any]:
        if block != self._next_block:
            raise ValueError(f"expected placement confirmation for block {self._next_block}")
        assignment = assignment_for_block(self._schedule, block)
        receipt = confirm_block_positions(
            assignment,
            position_geometry=self._geometry,
            all_radios_off=all_radios_off,
            input_fn=input_fn)
        self._next_block += 1
        return receipt

    @property
    def next_block(self) -> int:
        return self._next_block


def crossover_contract() -> dict[str, Any]:
    """Return the immutable science and resource contract for plan writers."""
    return {
        "schema": CROSSOVER_SCHEMA,
        "schedule_blocks": BLOCK_COUNT,
        "capture_count": CAPTURE_COUNT,
        "active_events": ACTIVE_EVENT_COUNT,
        "assignment_randomization": {
            "algorithm": "seeded uniformly selected admissible order",
            "blocks_1_to_4": "two of each A/P1-C/P2 and A/P2-C/P1 assignment",
            "blocks_5_to_8": "two of each A/P1-C/P2 and A/P2-C/P1 assignment",
            "maximum_identical_assignments_consecutively": 2,
            "strict_alternation_excluded": True,
        },
        "commanded_duration_per_active_ms": ACTIVE_DURATION_MS,
        "maximum_commanded_duration_ms": COMMAND_DURATION_CAP_MS,
        "score": {
            "metric": "absolute Pearson correlation of signed-10 q rows 0..30 against the fixed code",
            "threshold": CORRELATION_THRESHOLD,
            "alignment_search": False,
            "polarity_search": "absolute value only",
            "guard_row_31_included": False,
            "new_gate": False,
            "report_by_receiver_position_cell": True,
            "cell_pass_rule": (
                "all four bounded-active scores >=0.80 and all four source-off plus four ARM-only "
                "scores <0.80 within that receiver-position cell"),
        },
        "stop_rule": "stop on first identity, placement, profile, capture, source, timing, stop, or restoration failure; no retries",
        "source_location": "Board B remains fixed for the campaign",
        "radio_movement_rule": "verify A/B/C radio-off immediately before and after every block placement confirmation",
        "interpretation": "two-unit/two-position diagnostic only; no RF power, sample-rate, RF-time, or population calibration",
    }
