"""Preregistration schedule and screen gates for the rawburst offset-placement study."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from statistics import median
from typing import Any, Iterable

from .rawburst_gates import MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US


CELLS: dict[str, dict[str, Any]] = {
    "receiver_dminus6": {
        "assignment": "receiver_board",
        "source_pll_offset_units": 0,
        "receiver_pll_offset_units": 6,
        "relative_offset_units": -6,
    },
    "source_dminus6": {
        "assignment": "source_board",
        "source_pll_offset_units": -6,
        "receiver_pll_offset_units": 0,
        "relative_offset_units": -6,
    },
    "receiver_dplus6": {
        "assignment": "receiver_board",
        "source_pll_offset_units": 0,
        "receiver_pll_offset_units": -6,
        "relative_offset_units": 6,
    },
    "source_dplus6": {
        "assignment": "source_board",
        "source_pll_offset_units": 6,
        "receiver_pll_offset_units": 0,
        "relative_offset_units": 6,
    },
}

BLOCKS = 4
SAMPLES = 2048
SAMPLE_RATE_REPLAY_ASSUMPTION_HZ = 40_000_000
MIN_ACTIVE_COHERENCE = 0.8
MIN_ASSOCIATION_PAIRS = 12
MIN_ASSOCIATION_PAIRS_PER_CELL = 3
MIN_MEDIAN_COHERENCE_CONTRAST = 0.20
MAX_ASSIGNMENT_MEDIAN_DELTA = 5.0e-5


def method_spec() -> dict[str, Any]:
    """Return the immutable method fields the runner and analyzer enforce."""
    return {
        "channel": 1,
        "nominal_center_frequency_hz": 2_412_000_000,
        "sample_count": SAMPLES,
        "sample_rate_user_supplied_hz": SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
        "sample_rate_is_calibrated": False,
        "block_count": BLOCKS,
        "active_captures": 16,
        "source_off_controls": 16,
        "total_captures": 32,
        "active_source_pulse_ms": 30,
        "source_hard_gate_deadline_ms": 100,
        "active_sham_order": "two active-first and two source-off-first pairs per cell",
        "source_off_semantics": (
            "Actual TX offset is 0 with source_port omitted; pair/cell fields identify "
            "the intended active condition only. TX +/-6 cell shams both use RX 0."
        ),
        "offset_assignment_cells": [
            {"cell_id": "receiver_dminus6", "tx": 0, "rx": 6, "d": -6},
            {"cell_id": "source_dminus6", "tx": -6, "rx": 0, "d": -6},
            {"cell_id": "receiver_dplus6", "tx": 0, "rx": -6, "d": 6},
            {"cell_id": "source_dplus6", "tx": 6, "rx": 0, "d": 6},
        ],
    }


def registered_gates_spec() -> dict[str, Any]:
    """Return fixed integrity, attribution and sample-domain gate definitions."""
    return {
        "acquisition_integrity": "all 32 captures pass CAP20 count/hash/CRC/guard/overrun/unwritten/radio-off checks",
        "tx_shutdown": "all 16 active events pass TX_STOPPED, center restore, and shutdown readbacks",
        "source_association": {
            "active_coherence_greater_than_paired_source_off_minimum": MIN_ASSOCIATION_PAIRS,
            "pairs": 16,
            "median_active_minus_source_off_coherence_minimum": MIN_MEDIAN_COHERENCE_CONTRAST,
            "per_cell": {
                "higher_active_pairs_minimum": MIN_ASSOCIATION_PAIRS_PER_CELL,
                "pairs_per_cell": BLOCKS,
                "median_active_minus_source_off_coherence_minimum": MIN_MEDIAN_COHERENCE_CONTRAST,
                "all_four_cells_required_for_assignment_disposition": True,
            },
        },
        "phase_interpretability": {
            "minimum_active_lag1_coherence": MIN_ACTIVE_COHERENCE,
            "required_active_records": 16,
        },
        "source_gate_admission": {
            "required_active_captures": 16,
            "readback_requirements": "TX active and tone-gate register readback true before each active CAP20 request",
            "margin_calculation": (
                "remaining_us_lower_bound_at_host_reply - "
                "gate_readback_reply_to_cap20_write_ms * 1000"
            ),
            "minimum_margin_at_cap20_host_write_us": (
                MIN_SOURCE_GATE_MARGIN_AT_CAP20_WRITE_US
            ),
        },
        "assignment_comparison": {
            "metric": "source-assignment minus receiver-assignment active phase slope within each randomized block, at each matched d sign",
            "tolerance_cycles_per_sample": MAX_ASSIGNMENT_MEDIAN_DELTA,
            "tolerance_basis": "about 20% of the prior Board A +6 median slope 0.000254600 and >6 times its repeat MAD 8.25e-6",
            "assignment_dependent_rule": "absolute median source-minus-receiver block contrast exceeds tolerance and at least 3/4 blocks share its direction",
            "consistent_rule": "both signs have absolute median block contrast within tolerance and at least 3/4 blocks within tolerance",
            "otherwise": "INCONCLUSIVE",
        },
        "selectors": "record sampled selector and requested-offset-helper-called state on every INIT/ARM; this does not include center-restoration helper calls; any selector instability makes assignment result INCONCLUSIVE",
    }


def stop_criteria_spec() -> list[str]:
    return [
        "Stop at the first device/profile mismatch, selector/helper mismatch, source-off failure, CAP20 integrity failure, gate-admission failure, TX-stop/center-restore failure, or post-capture radio-off failure.",
        "Do not start another capture after any failed stop/recovery check.",
        "At session end, issue receiver OFF and source TX ESTOP, then verify both radio-off states; verify Board C status only if its CH340 port was recorded in preflight.",
    ]


def limitations_spec() -> list[str]:
    return [
        "The requested PLL units are not calibrated; the PHY exposes no frequency readback.",
        "The SDK selector is implementation telemetry, not hardware calibration or RF measurement.",
        "Host timing and paired source association do not measure absolute RF frequency, power, spectrum, or compliance.",
    ]


QUESTION = (
    "For matched requested TX-minus-RX settings of -6 and +6, does the finite "
    "sample-domain phase response depend on which of Board A/Board B receives "
    "the nonzero offset request?"
)
INTERPRETATION_BOUNDARY = (
    "Both firmware paths call the same private SDK PLL helper. The contrast is "
    "board-side assignment and radio context, not two different SDK setters."
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def build_schedule(seed: int) -> list[dict[str, Any]]:
    """Build four randomized 8-capture blocks with within-cell order balance."""
    _require(isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0,
             "randomization seed must be a nonnegative integer")
    rng = random.Random(seed)
    order_by_pair: dict[str, list[str]] = {}
    for cell_id in CELLS:
        orders = [["active", "source_off"], ["active", "source_off"],
                  ["source_off", "active"], ["source_off", "active"]]
        rng.shuffle(orders)
        for block in range(1, BLOCKS + 1):
            order_by_pair[f"b{block:02d}-{cell_id}"] = orders[block - 1]

    schedule: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCKS + 1):
        cell_order = list(CELLS)
        rng.shuffle(cell_order)
        for cell_id in cell_order:
            cell = CELLS[cell_id]
            pair_id = f"b{block:02d}-{cell_id}"
            for condition in order_by_pair[pair_id]:
                active = condition == "active"
                actual_source_offset = (
                    int(cell["source_pll_offset_units"]) if active else 0)
                actual_receiver_offset = int(cell["receiver_pll_offset_units"])
                sequence += 1
                schedule.append({
                    "sequence_index": sequence,
                    "block": block,
                    "pair_id": pair_id,
                    "cell_id": cell_id,
                    "assignment": cell["assignment"],
                    "condition": condition,
                    "active": active,
                    "source_off_control": not active,
                    "source_pll_offset_units_requested": actual_source_offset,
                    "receiver_pll_offset_units_requested": actual_receiver_offset,
                    "relative_tx_to_rx_pll_offset_units_requested": (
                        actual_source_offset - actual_receiver_offset),
                    "paired_active_relative_offset_units": int(cell["relative_offset_units"]),
                    "paired_active_source_offset_units": int(cell["source_pll_offset_units"]),
                })
    validate_schedule(schedule)
    return schedule


def validate_schedule(schedule: list[dict[str, Any]]) -> None:
    """Reject missing, relabeled, unbalanced, or falsely offset sham rows."""
    _require(isinstance(schedule, list) and len(schedule) == BLOCKS * len(CELLS) * 2,
             "schedule must contain 32 captures")
    _require([row.get("sequence_index") for row in schedule] ==
             list(range(1, len(schedule) + 1)), "schedule sequence indices are not contiguous")
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    cell_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    block_cells: dict[int, set[str]] = defaultdict(set)
    for row in schedule:
        cell_id = row.get("cell_id")
        _require(cell_id in CELLS, "schedule contains an unknown cell")
        cell = CELLS[cell_id]
        block = row.get("block")
        _require(isinstance(block, int) and not isinstance(block, bool) and 1 <= block <= BLOCKS,
                 "schedule contains an invalid block")
        _require(row.get("pair_id") == f"b{block:02d}-{cell_id}",
                 "pair identifier does not match its block/cell")
        active = row.get("condition") == "active"
        _require(row.get("condition") in {"active", "source_off"} and
                 row.get("active") is active and
                 row.get("source_off_control") is (not active),
                 "condition labels do not match active/sham flags")
        expected_tx = int(cell["source_pll_offset_units"]) if active else 0
        expected_rx = int(cell["receiver_pll_offset_units"])
        _require(row.get("source_pll_offset_units_requested") == expected_tx,
                 "source offset does not match the active cell or actual sham state")
        _require(row.get("receiver_pll_offset_units_requested") == expected_rx,
                 "receiver offset does not match the cell")
        _require(row.get("relative_tx_to_rx_pll_offset_units_requested") == expected_tx - expected_rx,
                 "actual TX-minus-RX label does not match requested settings")
        _require(row.get("paired_active_relative_offset_units") == cell["relative_offset_units"] and
                 row.get("paired_active_source_offset_units") == cell["source_pll_offset_units"],
                 "paired active-cell label changed")
        groups[str(row["pair_id"])].append(row)
        cell_rows[str(cell_id)].append(row)
        block_cells[block].add(str(cell_id))

    _require(len(groups) == BLOCKS * len(CELLS), "schedule must have 16 unique pairs")
    for pair in groups.values():
        _require(len(pair) == 2 and {r["condition"] for r in pair} == {"active", "source_off"},
                 "each pair must contain one active capture and one source-off control")
        _require(len({(r["receiver_pll_offset_units_requested"],
                       r["paired_active_relative_offset_units"]) for r in pair}) == 1,
                 "paired active/sham labels differ")
    for cell_id, rows in cell_rows.items():
        _require(len(rows) == BLOCKS * 2, f"cell {cell_id} must have eight captures")
        first_conditions = [
            min((r for r in groups[f"b{block:02d}-{cell_id}"]),
                key=lambda r: r["sequence_index"])["condition"]
            for block in range(1, BLOCKS + 1)
        ]
        _require(first_conditions.count("active") == 2,
                 f"cell {cell_id} active/sham order must be balanced 2/2")
    _require(all(cells == set(CELLS) for cells in block_cells.values()),
             "each block must contain all four cells")


def analyze_metrics(metrics: Iterable[dict[str, Any]], *,
                    schedule: list[dict[str, Any]],
                    integrity_pass: bool = True,
                    final_safe_off: bool = True) -> dict[str, Any]:
    """Apply registered gates only after binding rows to the frozen schedule."""
    validate_schedule(schedule)
    rows = list(metrics)
    _require(len(schedule) == 32, "frozen schedule must contain 32 entries")
    active_rows = [row for row in rows if row.get("condition") == "active"]
    sham_rows = [row for row in rows if row.get("condition") == "source_off"]
    _require(len(rows) == len(schedule) and len(active_rows) == 16 and len(sham_rows) == 16,
             "analysis requires all 32 metric rows")
    expected_by_sequence = {row["sequence_index"]: row for row in schedule}
    seen_sequences: set[int] = set()
    pairs: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    counts_by_cell: dict[str, dict[str, int]] = {
        cell_id: {"active": 0, "source_off": 0} for cell_id in CELLS
    }
    for row in rows:
        sequence = row.get("sequence_index")
        _require(isinstance(sequence, int) and not isinstance(sequence, bool) and
                 sequence in expected_by_sequence and sequence not in seen_sequences,
                 "metric rows have a missing, duplicate, or unknown sequence index")
        seen_sequences.add(sequence)
        expected = expected_by_sequence[sequence]
        for key in (
                "pair_id", "block", "cell_id", "condition", "active",
                "source_off_control", "source_pll_offset_units_requested",
                "receiver_pll_offset_units_requested",
                "relative_tx_to_rx_pll_offset_units_requested"):
            _require(row.get(key) == expected[key],
                     f"metric {key} does not match frozen sequence {sequence}")
        cell_id = row.get("cell_id")
        _require(cell_id in CELLS, "metric row has an unknown cell")
        condition = row.get("condition")
        _require(condition in {"active", "source_off"}, "metric row has an invalid condition")
        pair_id = row.get("pair_id")
        _require(isinstance(pair_id, str) and pair_id, "metric row has no pair identifier")
        _require(pair_id.startswith("b") and pair_id.endswith(f"-{cell_id}"),
                 "metric pair identifier does not match its cell")
        active = condition == "active"
        cell = CELLS[str(cell_id)]
        expected_source_offset = int(cell["source_pll_offset_units"]) if active else 0
        expected_receiver_offset = int(cell["receiver_pll_offset_units"])
        _require(row.get("source_pll_offset_units_requested") == expected_source_offset,
                 f"source offset does not match {condition} state in {pair_id}")
        _require(row.get("receiver_pll_offset_units_requested") == expected_receiver_offset,
                 f"receiver offset does not match cell in {pair_id}")
        _require(isinstance(row.get("receiver_requested_offset_helper_called"), bool) and
                 row["receiver_requested_offset_helper_called"] == (expected_receiver_offset != 0),
                 f"receiver offset-helper state does not match request in {pair_id}")
        source_helper_called = row.get("source_requested_offset_helper_called")
        if active:
            _require(isinstance(source_helper_called, bool) and
                     source_helper_called == (expected_source_offset != 0),
                     f"source offset-helper state does not match request in {pair_id}")
        else:
            _require(source_helper_called is None and
                row.get("source_phy_xtal_selector_sampled") is None,
                     f"source-off control contains source ARM telemetry in {pair_id}")
        counts_by_cell[str(cell_id)][str(condition)] += 1
        if condition in pairs[pair_id]:
            raise ValueError(f"duplicate {condition} metric in pair {pair_id}")
        coherence = row.get("lag1_coherence")
        slope = row.get("phase_slope_cycles_per_sample")
        _require(isinstance(coherence, (int, float)) and math.isfinite(coherence) and
                 0.0 <= coherence <= 1.0, "lag-one coherence must be finite and in [0,1]")
        _require(isinstance(slope, (int, float)) and math.isfinite(slope),
                 "phase slope must be finite")
        _require(row.get("sample_count") == SAMPLES,
                 f"metric sample count does not match registered size in {pair_id}")
        pairs[pair_id][condition] = row
    _require(seen_sequences == set(expected_by_sequence),
             "analysis omitted a frozen schedule entry")
    _require(len(pairs) == 16 and all(set(pair) == {"active", "source_off"}
                                     for pair in pairs.values()),
             "analysis requires 16 complete active/sham pairs")
    _require(all(counts == {"active": BLOCKS, "source_off": BLOCKS}
                 for counts in counts_by_cell.values()),
             "analysis requires four active and four source-off metrics in every cell")
    for pair_id, pair in pairs.items():
        _require(pair["active"].get("cell_id") == pair["source_off"].get("cell_id"),
                 f"active/sham cell mismatch in {pair_id}")

    contrasts = [pair["active"]["lag1_coherence"] - pair["source_off"]["lag1_coherence"]
                 for pair in pairs.values()]
    higher_pairs = sum(value > 0 for value in contrasts)
    median_contrast = float(median(contrasts))
    association_by_cell: dict[str, dict[str, Any]] = {}
    for cell_id in CELLS:
        cell_pairs = [pair for pair in pairs.values()
                      if pair["active"].get("cell_id") == cell_id]
        cell_contrasts = [pair["active"]["lag1_coherence"] -
                          pair["source_off"]["lag1_coherence"]
                          for pair in cell_pairs]
        cell_higher_pairs = sum(value > 0 for value in cell_contrasts)
        cell_median_contrast = float(median(cell_contrasts))
        cell_pass = (cell_higher_pairs >= MIN_ASSOCIATION_PAIRS_PER_CELL and
                     cell_median_contrast >= MIN_MEDIAN_COHERENCE_CONTRAST)
        association_by_cell[cell_id] = {
            "result": "PASS" if cell_pass else "INCONCLUSIVE",
            "active_coherence_greater_than_paired_source_off": cell_higher_pairs,
            "pair_count": len(cell_contrasts),
            "median_active_minus_source_off_coherence": cell_median_contrast,
            "required_higher_pairs": MIN_ASSOCIATION_PAIRS_PER_CELL,
            "required_median_contrast": MIN_MEDIAN_COHERENCE_CONTRAST,
        }
    pooled_association_pass = (higher_pairs >= MIN_ASSOCIATION_PAIRS and
                               median_contrast >= MIN_MEDIAN_COHERENCE_CONTRAST)
    association_pass = (pooled_association_pass and
                        all(value["result"] == "PASS"
                            for value in association_by_cell.values()))
    association = {
        "result": "PASS" if association_pass else "INCONCLUSIVE",
        "pooled_diagnostic_result": "PASS" if pooled_association_pass else "INCONCLUSIVE",
        "active_coherence_greater_than_paired_source_off": higher_pairs,
        "pair_count": len(contrasts),
        "median_active_minus_source_off_coherence": median_contrast,
        "required_higher_pairs": MIN_ASSOCIATION_PAIRS,
        "required_median_contrast": MIN_MEDIAN_COHERENCE_CONTRAST,
        "per_cell": association_by_cell,
        "all_cells_required_for_assignment_disposition": True,
        "scope": "Coherence association gate only; coherence is not RF power.",
    }

    active_valid = all(row["lag1_coherence"] >= MIN_ACTIVE_COHERENCE
                       for row in active_rows)
    phase_gate = {
        "result": "PASS" if active_valid else "INCONCLUSIVE",
        "active_records_above_minimum_coherence": sum(
            row["lag1_coherence"] >= MIN_ACTIVE_COHERENCE for row in active_rows),
        "active_record_count": len(active_rows),
        "minimum_lag1_coherence": MIN_ACTIVE_COHERENCE,
    }

    def median_and_mad(values: list[float]) -> tuple[float, float]:
        center = float(median(values))
        return center, float(median([abs(value - center) for value in values]))

    active_slopes = {
        cell_id: [float(row["phase_slope_cycles_per_sample"]) for row in active_rows
                  if row.get("cell_id") == cell_id]
        for cell_id in CELLS
    }
    cell_summaries: dict[str, dict[str, Any]] = {}
    for cell_id, values in active_slopes.items():
        center, mad = median_and_mad(values)
        cell_summaries[cell_id] = {
            "values_cycles_per_sample": values,
            "median_cycles_per_sample": center,
            "median_absolute_deviation_cycles_per_sample": mad,
            "capture_count": len(values),
        }

    deltas: dict[str, dict[str, Any]] = {}
    for sign, rx_cell, tx_cell in (
            ("-6", "receiver_dminus6", "source_dminus6"),
            ("+6", "receiver_dplus6", "source_dplus6")):
        receiver_by_block = {
            int(row["block"]): float(row["phase_slope_cycles_per_sample"])
            for row in active_rows if row.get("cell_id") == rx_cell
        }
        source_by_block = {
            int(row["block"]): float(row["phase_slope_cycles_per_sample"])
            for row in active_rows if row.get("cell_id") == tx_cell
        }
        block_differences = [source_by_block[block] - receiver_by_block[block]
                             for block in range(1, BLOCKS + 1)]
        assignment_cells_associated = (
            association_by_cell[rx_cell]["result"] == "PASS" and
            association_by_cell[tx_cell]["result"] == "PASS"
        )
        median_difference, difference_mad = median_and_mad(block_differences)
        directional_blocks = (
            sum(value * median_difference > 0 for value in block_differences)
            if abs(median_difference) > MAX_ASSIGNMENT_MEDIAN_DELTA else 0
        )
        within_blocks = sum(abs(value) <= MAX_ASSIGNMENT_MEDIAN_DELTA
                            for value in block_differences)
        dependent_gate = (
            assignment_cells_associated and
            abs(median_difference) > MAX_ASSIGNMENT_MEDIAN_DELTA and
            directional_blocks >= 3
        )
        within_tolerance = (
            assignment_cells_associated and
            abs(median_difference) <= MAX_ASSIGNMENT_MEDIAN_DELTA and
            within_blocks >= 3
        )
        deltas[sign] = {
            "relative_setting_units": int(sign),
            "receiver_assignment_cell": rx_cell,
            "source_assignment_cell": tx_cell,
            "receiver_board_assignment_median_cycles_per_sample": cell_summaries[rx_cell]["median_cycles_per_sample"],
            "source_board_assignment_median_cycles_per_sample": cell_summaries[tx_cell]["median_cycles_per_sample"],
            "source_minus_receiver_by_block_cycles_per_sample": block_differences,
            "median_source_minus_receiver_cycles_per_sample": median_difference,
            "median_absolute_deviation_of_block_difference_cycles_per_sample": difference_mad,
            "blocks_matching_median_difference_direction": directional_blocks,
            "blocks_with_absolute_difference_within_tolerance": within_blocks,
            "both_assignment_cells_source_associated": assignment_cells_associated,
            "tolerance_cycles_per_sample": MAX_ASSIGNMENT_MEDIAN_DELTA,
            "assignment_dependent_gate_pass": dependent_gate,
            "within_screen_tolerance_gate_pass": within_tolerance,
            "interpretation": "Four randomized blocks; descriptive screen, not a population estimate.",
        }
    if not integrity_pass or not final_safe_off:
        disposition = "FAIL"
    elif not association_pass or not active_valid:
        disposition = "INCONCLUSIVE"
    elif any(value["assignment_dependent_gate_pass"] for value in deltas.values()):
        disposition = "ASSIGNMENT-DEPENDENT-ON-THIS-BOARD-PAIR"
    elif all(value["within_screen_tolerance_gate_pass"] for value in deltas.values()):
        disposition = "ASSIGNMENT-CONSISTENT-WITHIN-SCREEN-TOLERANCE"
    else:
        disposition = "INCONCLUSIVE"

    receiver_selectors = {row.get("receiver_phy_xtal_selector_sampled")
                          for row in rows}
    source_selectors = {row.get("source_phy_xtal_selector_sampled")
                        for row in active_rows}
    selector_values_valid = (
        len(receiver_selectors) == 1 and next(iter(receiver_selectors)) in {0, 1, 2} and
        len(source_selectors) == 1 and next(iter(source_selectors)) in {0, 1, 2}
    )
    if not selector_values_valid and disposition != "FAIL":
        disposition = "INCONCLUSIVE"

    return {
        "result": disposition,
        "acquisition_integrity": "PASS" if integrity_pass else "FAIL",
        "final_safe_off": "PASS" if final_safe_off else "FAIL",
        "source_association_gate": association,
        "phase_interpretability_gate": phase_gate,
        "active_phase_slope_by_cell": cell_summaries,
        "same_relative_setting_assignment_comparisons": deltas,
        "assignment_tolerance_cycles_per_sample": MAX_ASSIGNMENT_MEDIAN_DELTA,
        "assignment_tolerance_basis": (
            "5e-5 cycles/sample is about 20% of the prior Board A +6 median slope "
            "(0.000254600) and over six times its reported repeat MAD (8.25e-6); "
            "a dependent result additionally requires at least three of four block "
            "contrasts to share the median-difference direction."
        ),
        "sample_rate_replay_assumption_hz": SAMPLE_RATE_REPLAY_ASSUMPTION_HZ,
        "requested_offsets_are_calibrated": False,
        "sample_rate_is_calibrated": False,
        "phy_xtal_selector_values": {
            "receiver_board": sorted(receiver_selectors, key=lambda x: (x is None, x)),
            "source_board": sorted(source_selectors, key=lambda x: (x is None, x)),
            "values_valid_and_stable": selector_values_valid,
            "interpretation": (
                "Per-capture SDK selector sampled at receiver INIT or source ARM; "
                "requested_offset_helper_called identifies the requested nonzero-offset branch; "
                "radio-off restoration calls are tracked by separate shutdown receipts."
            ),
        },
        "limitations": [
            "Both firmware paths call the same private SDK PLL helper; the screen compares board-side assignment and radio context.",
            "Any assignment conclusion applies only to this Board A/Board B pair and these requested settings.",
            "Coherence and phase slope are sample-domain statistics, not RF power or calibrated frequency.",
            "The requested PLL units and 40 MS/s replay scale remain uncalibrated.",
        ],
    }
