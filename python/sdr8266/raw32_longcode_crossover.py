"""Versioned schedule and operator gate for a BANK32 receiver-station crossover.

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

CROSSOVER_SCHEMA = "sdr8266-raw32-longcode-crossover/4"
GEOMETRY_SCHEMA = "sdr8266-raw32-longcode-position-geometry/2"
POSITION_SCHEMA = "sdr8266-raw32-position-record/2"
STATION_BUNDLE_SCOPE = (
    "P1/P2 receiver-station bundle: measured location and bearing, receiver orientation, "
    "receiver cable route and fixation, and local environment; not a pure translation effect")
SCIENTIFIC_QUESTION = (
    "Does the fixed 31-chip BANK32 score follow receiver identity or P1/P2 station assignment "
    "(measured location/bearing, receiver orientation, cable route/fixation, and local environment) "
    "when Boards A and C cross around fixed source Board B?")
SCIENTIFIC_HYPOTHESES = {
    "H_receiver": "the fixed score pattern follows Board A/C across both receiver stations",
    "H_position": "the fixed score pattern follows the P1/P2 station bundle across both receivers",
    "H_interaction_or_unstable": (
        "neither receiver nor station-bundle effect repeats consistently in four active blocks per cell"),
}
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
                    raise ValueError("each receiver-station-bundle-condition cell must contain four banks")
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


def validate_position_geometry(value: Any) -> dict[str, Any]:
    """Validate the measured Board B source and P1/P2 receiver-station setup.

    Coordinate points, source setup, bearing reference, height datum and
    orientation convention are explicit operator records. P1/P2 outcomes
    bundle location with station-specific orientation, cabling and surroundings;
    they are not a pure translation effect or an RF calibration.
    """
    required_root = {
        "schema", "coordinate_datum", "bearing_convention", "height_datum", "source",
        "orientation_convention", *POSITIONS,
    }
    if not isinstance(value, Mapping) or set(value) != required_root:
        raise ValueError(
            "station geometry must define the versioned datum, Board B source setup, and exactly P1/P2")
    if value.get("schema") != GEOMETRY_SCHEMA:
        raise ValueError(f"position geometry schema must be {GEOMETRY_SCHEMA}")

    coordinate_datum = value["coordinate_datum"]
    coordinate_fields = {"source_point", "receiver_point", "bearing_zero_mark"}
    if not isinstance(coordinate_datum, Mapping) or set(coordinate_datum) != coordinate_fields:
        raise ValueError(
            "coordinate_datum must define source_point, receiver_point, and bearing_zero_mark")
    normalized_datum: dict[str, str] = {}
    for field in sorted(coordinate_fields):
        reference = coordinate_datum[field]
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError(f"coordinate_datum.{field} must be a non-empty measurement reference")
        normalized_datum[field] = reference.strip()

    normalized: dict[str, Any] = {
        "schema": GEOMETRY_SCHEMA,
        "coordinate_datum": normalized_datum,
    }
    for field in ("bearing_convention", "height_datum", "orientation_convention"):
        convention = value[field]
        if not isinstance(convention, str) or not convention.strip():
            raise ValueError(f"{field} must be a non-empty shared measurement convention")
        normalized[field] = convention.strip()

    source = value["source"]
    source_fields = {"height_cm", "orientation_deg", "cable_route",
                     "nearby_conductors", "placement_fixation"}
    if not isinstance(source, Mapping) or set(source) != source_fields:
        raise ValueError(
            "source setup must record Board B height, orientation, cable route, nearby conductors, and fixation")
    normalized_source: dict[str, Any] = {}
    for field in ("height_cm", "orientation_deg"):
        raw = source[field]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
            raise ValueError(f"source.{field} must be a finite number")
        normalized_source[field] = float(raw)
    if normalized_source["height_cm"] < 0:
        raise ValueError("source height must be nonnegative")
    if not 0 <= normalized_source["orientation_deg"] < 360:
        raise ValueError("source orientation must be in [0, 360)")
    for field in ("cable_route", "placement_fixation"):
        description = source[field]
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"source.{field} must be a non-empty description")
        normalized_source[field] = description.strip()
    source_conductors = source["nearby_conductors"]
    conductor_fields = {"status", "description"}
    if not isinstance(source_conductors, Mapping) or set(source_conductors) != conductor_fields:
        raise ValueError("source.nearby_conductors must define status and description")
    source_status = source_conductors["status"]
    if source_status not in ("OBSERVED", "NONE_OBSERVED"):
        raise ValueError("source.nearby_conductors.status must be OBSERVED or NONE_OBSERVED")
    source_description = source_conductors["description"]
    if not isinstance(source_description, str) or not source_description.strip():
        raise ValueError("source.nearby_conductors.description must be non-empty")
    source_description = source_description.strip()
    if source_status == "NONE_OBSERVED" and "none observed" not in source_description.casefold():
        raise ValueError("source.nearby_conductors must explicitly say none observed")
    normalized_source["nearby_conductors"] = {
        "status": source_status,
        "description": source_description,
    }
    normalized["source"] = normalized_source

    for position in POSITIONS:
        item = value[position]
        if not isinstance(item, Mapping):
            raise ValueError(f"{position} geometry must be an object")
        required = {"distance_cm_from_B", "bearing_deg_from_B", "height_cm",
                    "orientation_deg", "distance_method", "cable_route",
                    "nearby_conductors", "placement_fixation"}
        if set(item) != required:
            raise ValueError(
                f"{position} must record distance, angles, distance_method, cable_route, "
                "nearby_conductors, and placement_fixation")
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

        normalized_item: dict[str, Any] = dict(numbers)
        for field in ("distance_method", "cable_route", "placement_fixation"):
            description = item[field]
            if not isinstance(description, str) or not description.strip():
                raise ValueError(f"{position}.{field} must be a non-empty description")
            normalized_item[field] = description.strip()

        conductors = item["nearby_conductors"]
        conductor_fields = {"status", "description"}
        if not isinstance(conductors, Mapping) or set(conductors) != conductor_fields:
            raise ValueError(
                f"{position}.nearby_conductors must define status and description")
        status = conductors["status"]
        if status not in ("OBSERVED", "NONE_OBSERVED"):
            raise ValueError(
                f"{position}.nearby_conductors.status must be OBSERVED or NONE_OBSERVED")
        description = conductors["description"]
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"{position}.nearby_conductors.description must be non-empty")
        description = description.strip()
        if status == "NONE_OBSERVED" and "none observed" not in description.casefold():
            raise ValueError(
                f"{position}.nearby_conductors must explicitly say none observed")
        normalized_item["nearby_conductors"] = {
            "status": status,
            "description": description,
        }
        normalized[position] = normalized_item

    if tuple(normalized["P1"][key] for key in
             ("distance_cm_from_B", "bearing_deg_from_B", "height_cm")) == tuple(
                 normalized["P2"][key] for key in
                 ("distance_cm_from_B", "bearing_deg_from_B", "height_cm")):
        raise ValueError("P1 and P2 must be distinct recorded receiver stations")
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
        f"Place A at station {assignment['receiver_positions']['A']} and "
        f"C at station {assignment['receiver_positions']['C']} using frozen P1/P2 marks; "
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
        "position_measurement_scope": STATION_BUNDLE_SCOPE,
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
            "report_by_receiver_station_bundle_cell": True,
            "position_effect_scope": STATION_BUNDLE_SCOPE,
            "cell_pass_rule": (
                "all four bounded-active scores >=0.80 and all four source-off plus four ARM-only "
                "scores <0.80 within that receiver-station-bundle cell"),
        },
        "stop_rule": "stop on first identity, placement, profile, capture, source, timing, stop, or restoration failure; no retries",
        "source_location": "Board B remains fixed for the campaign",
        "position_effect_scope": STATION_BUNDLE_SCOPE,
        "radio_movement_rule": "verify A/B/C radio-off immediately before and after every block placement confirmation",
        "interpretation": (
            "two-receiver/two-station-bundle diagnostic only; P1/P2 effects combine measured location/bearing, "
            "receiver orientation, receiver cable route/fixation, and local environment; not pure translation; "
            "no RF power, sample-rate, RF-time, or population calibration"),
    }
