"""Offline pulse-template score study for the proposed RAW32 snapshot bank.

The TX021 corpus is used only to characterize complete-capture 64-word q
distributions. Its active source was one 30 ms RAWBURST_WINDOW, not the
four-pulse toneburst used by the candidate bank. No TX021 window is treated as
a labeled pulse sample or as an independent trial.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import statistics
import struct
import zlib
from pathlib import Path
from typing import Any, Sequence


PLAN_REL = (
    "evidence/physical/tx021-source-state-20261201/"
    "run-20261201T112958Z-AE1BF552D4F254B4/preregistration.json"
)
RUN_REL = (
    "evidence/physical/tx021-source-state-20261201/"
    "run-20261201T112958Z-AE1BF552D4F254B4/run-order.json"
)
ANALYSIS_REL = (
    "evidence/physical/tx021-source-state-20261201/"
    "run-20261201T112958Z-AE1BF552D4F254B4/analysis.json"
)
EXPECTED_PLAN_SHA256 = "C15479C9AA25B4BDC5A74A118D3FBE25C4953C7105B249108AC06D6459C2D604"
EXPECTED_RUN_SHA256 = "4FB29BD023ACFB36E5851479C8B625C3763F676CBBBBF74CEB257788F9FED165"
EXPECTED_ANALYSIS_SHA256 = "9DC910CF23EB03B3A12C2F38BCC468A510E97C1FC956DC156D3973746163914E"

CONDITIONS = ("source-off", "arm-only", "bounded-active")
SAMPLE_COUNT = 2048
WINDOW_SIZE = 64
WINDOW_COUNT = SAMPLE_COUNT // WINDOW_SIZE
BANK_ROW_COUNTS = (31, 32)
BANK_FIRST_OFFSET_US = 1000
BANK_ROW_PERIOD_US = 2200
SEARCH_MIN_OFFSET_US = -5000
SEARCH_MAX_OFFSET_US = 5000
SEARCH_STEP_US = 250
PULSE_ON_US = 10_000
PULSE_GAP_US = 10_000
PULSE_COUNT = 4
PULSE_TOTAL_US = PULSE_COUNT * PULSE_ON_US + (PULSE_COUNT - 1) * PULSE_GAP_US
EDGE_LATENESS_BUDGET_US = 2000
_BASE_EDGE_OFFSETS_US = tuple(range(0, PULSE_TOTAL_US + 1, PULSE_ON_US))
EDGE_LATENESS_SCENARIOS = {
    "edges_on_time": (0, 0, 0, 0, 0, 0, 0, 0),
    "on_edges_2ms_late": (0, 0, 2000, 0, 2000, 0, 2000, 0),
    "off_edges_2ms_late": (0, 2000, 0, 2000, 0, 2000, 0, 2000),
    "monotone_drift_to_2ms": (0, 286, 571, 857, 1143, 1429, 1714, 2000),
}
SIMULATION_SEED = 82661201
SIMULATION_BANKS_PER_CLASS = 4000
SCORE_GATE = 0.65


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 1024 if value & 0x200 else value


def q_windows_raw32(payload: bytes, sample_count: int = SAMPLE_COUNT,
                    window_size: int = WINDOW_SIZE) -> tuple[float, ...]:
    """Decode signed-10 A/B codes and compute non-overlapping window q values.

    Uses only the Python standard library. The upper twelve RAW32 bits are
    ignored. The return value is a set of nested observations from one record.
    """
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    if (not isinstance(sample_count, int) or isinstance(sample_count, bool)
            or sample_count <= 0 or len(payload) != sample_count * 4):
        raise ValueError("RAW32 payload length must equal four bytes per sample")
    if (not isinstance(window_size, int) or isinstance(window_size, bool)
            or window_size <= 0 or sample_count % window_size):
        raise ValueError("window size must evenly divide sample_count")

    words = tuple(word[0] for word in struct.iter_unpack("<I", payload))
    output: list[float] = []
    for start in range(0, sample_count, window_size):
        squares = []
        for word in words[start:start + window_size]:
            a = _signed10(word)
            b = _signed10(word >> 10)
            squares.append(a * a + b * b)
        output.append(math.sqrt(math.fsum(squares) / window_size) / 512.0)
    return tuple(output)


def _expected_capture_integrity(row: dict[str, Any], sidecar: dict[str, Any],
                                payload: bytes) -> None:
    if row.get("result") != "PASS":
        raise ValueError("TX021 run row is not PASS")
    if sidecar.get("result") != "PASS":
        raise ValueError("TX021 capture sidecar is not PASS")
    if sidecar.get("tx021_condition") != row.get("condition"):
        raise ValueError("capture condition differs from run-order row")
    if sidecar.get("sample_count") != SAMPLE_COUNT or len(payload) != SAMPLE_COUNT * 4:
        raise ValueError("TX021 payload must contain exactly 2,048 RAW32 words")
    digest = _sha256(payload)
    crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
    if row.get("payload_sha256", "").upper() != digest:
        raise ValueError("payload SHA-256 differs from TX021 run-order")
    if sidecar.get("payload_sha256", "").upper() != digest:
        raise ValueError("payload SHA-256 differs from TX021 sidecar")
    if sidecar.get("payload_crc32_actual", "").upper() != crc:
        raise ValueError("payload CRC-32 differs from TX021 sidecar")
    if sidecar.get("payload_crc32_expected", "").upper() != crc:
        raise ValueError("expected payload CRC-32 differs from TX021 sidecar")
    if sidecar.get("encoding") != "raw32-le-u32":
        raise ValueError("TX021 encoding is not RAW32 little-endian u32")
    end = sidecar.get("capture_end_checks", {})
    if (end.get("changed") != SAMPLE_COUNT or end.get("outside") != 0
            or end.get("guard") != 0 or end.get("radio_off") != 1):
        raise ValueError("TX021 capture integrity or final radio-off gate failed")
    binding = sidecar.get("campaign_row_binding", {})
    if (binding.get("global_sequence") != row.get("sequence")
            or binding.get("condition") != row.get("condition")
            or binding.get("payload_sha256", "").upper() != digest):
        raise ValueError("TX021 campaign row binding differs from the payload")


def _cpp_constant(source: str, name: str) -> int:
    match = re.search(
        rf"constexpr\s+uint(?:8|16|32)_t\s+{re.escape(name)}\s*=\s*(\d+)\s*;",
        source,
    )
    if match is None:
        raise ValueError(f"pinned TX source constant is missing: {name}")
    return int(match.group(1))


def load_tx021_q_distributions(repo_root: str | Path) -> dict[str, Any]:
    """Hash-check the completed TX021 corpus and extract per-capture q arrays."""
    root = Path(repo_root).resolve()
    plan_path = root / PLAN_REL
    run_path = root / RUN_REL
    analysis_path = root / ANALYSIS_REL
    for path in (plan_path, run_path, analysis_path):
        if not path.is_file():
            raise ValueError(f"required TX021 evidence is missing: {path}")
    plan_bytes = plan_path.read_bytes()
    run_bytes = run_path.read_bytes()
    analysis_bytes = analysis_path.read_bytes()
    plan_sha = _sha256(plan_bytes)
    run_sha = _sha256(run_bytes)
    analysis_sha = _sha256(analysis_bytes)
    if plan_sha != EXPECTED_PLAN_SHA256:
        raise ValueError("TX021 preregistration hash differs from the fixed campaign")
    if run_sha != EXPECTED_RUN_SHA256:
        raise ValueError("TX021 run-order hash differs from the completed campaign")
    if analysis_sha != EXPECTED_ANALYSIS_SHA256:
        raise ValueError("TX021 final analysis hash differs from the corrected result")

    plan = _read_json(plan_path)
    run = _read_json(run_path)
    analysis = _read_json(analysis_path)
    if plan.get("schema") != "sdr8266-tx021-source-state-preregistration/1":
        raise ValueError("TX021 plan schema mismatch")
    if run.get("schema") != "sdr8266-tx021-source-state-run-order/1":
        raise ValueError("TX021 run-order schema mismatch")
    if (run.get("result") != "PASS" or run.get("completed_sequence_count") != 18
            or run.get("capture_retry_count") != 0
            or run.get("all_devices_radio_off_verified") is not True
            or run.get("restoration_result") != "PASS"):
        raise ValueError("TX021 run is not the completed, no-retry restored run")
    if (plan.get("outputs", {}).get("analysis") != ANALYSIS_REL
            or plan.get("outputs", {}).get("preregistration") != PLAN_REL
            or plan.get("outputs", {}).get("run_order") != RUN_REL):
        raise ValueError("TX021 plan output paths differ from the fixed evidence paths")
    if (run.get("preregistration_sha256", "").upper() != plan_sha
            or analysis.get("preregistration_sha256", "").upper() != plan_sha
            or analysis.get("run_order_sha256", "").upper() != run_sha
            or analysis.get("result") != "PASS"):
        raise ValueError("TX021 plan/run/analysis binding does not pass")
    plan_rows = plan.get("schedule")
    run_rows = run.get("captures")
    if (not isinstance(plan_rows, list) or not isinstance(run_rows, list)
            or len(plan_rows) != 18 or len(run_rows) != 18):
        raise ValueError("TX021 must contain exactly 18 scheduled and completed rows")

    captures: list[dict[str, Any]] = []
    counts = {condition: 0 for condition in CONDITIONS}
    for expected_sequence, (scheduled, row) in enumerate(zip(plan_rows, run_rows), start=1):
        if (scheduled.get("sequence") != expected_sequence
                or row.get("sequence") != expected_sequence
                or row.get("condition") != scheduled.get("condition")):
            raise ValueError("TX021 plan and run-order rows differ or are reordered")
        condition = row.get("condition")
        if condition not in counts:
            raise ValueError("TX021 contains an unknown source condition")
        counts[condition] += 1
        sidecar_rel = row.get("capture_sidecar")
        payload_rel = row.get("payload")
        if not isinstance(sidecar_rel, str) or not isinstance(payload_rel, str):
            raise ValueError("TX021 row lacks payload/sidecar paths")
        payload_path = root / Path(payload_rel)
        sidecar_path = root / Path(sidecar_rel)
        if not payload_path.is_file() or not sidecar_path.is_file():
            raise ValueError(f"TX021 row {expected_sequence} payload or sidecar is missing")
        payload = payload_path.read_bytes()
        sidecar_bytes = sidecar_path.read_bytes()
        sidecar = _read_json(sidecar_path)
        if _sha256(sidecar_bytes) != row.get("capture_sidecar_sha256", "").upper():
            raise ValueError(f"TX021 row {expected_sequence} sidecar hash mismatch")
        _expected_capture_integrity(row, sidecar, payload)
        q_values = q_windows_raw32(payload)
        if len(q_values) != WINDOW_COUNT:
            raise ValueError("TX021 q window count is not 32")
        captures.append({
            "sequence": expected_sequence,
            "block": row.get("block"),
            "condition": condition,
            "payload_sha256": _sha256(payload),
            "sidecar_sha256": _sha256(sidecar_bytes),
            "q64": q_values,
            "q64_mean": statistics.fmean(q_values),
            "q64_median": statistics.median(q_values),
            "q64_population_sd": statistics.pstdev(q_values),
        })
        if condition == "bounded-active":
            start_ack = sidecar.get("source_control", {}).get("start", {}).get("start_ack", "")
            commands = sidecar.get("tx021_commands", [])
            if ("mode=rawburst-window pulse_ms=30" not in start_ack
                    or "TX START RAWBURST_WINDOW" not in commands):
                raise ValueError("TX021 active condition is not a single 30 ms RAWBURST_WINDOW")
        elif condition == "arm-only":
            commands = sidecar.get("tx021_commands", [])
            if any(command == "TX START RAWBURST_WINDOW" for command in commands):
                raise ValueError("TX021 ARM-only condition unexpectedly issued TX START")
    if counts != {condition: 6 for condition in CONDITIONS}:
        raise ValueError("TX021 must contain six capture units per condition")

    tx_source_rel = "specimens/tx/src/main.cpp"
    tx_source_path = root / tx_source_rel
    if not tx_source_path.is_file():
        raise ValueError("pinned TX source file is missing")
    tx_source_bytes = tx_source_path.read_bytes()
    tx_source_sha = _sha256(tx_source_bytes)
    pinned_source_sha = plan.get("implementation_file_sha256", {}).get(tx_source_rel, "").upper()
    if not pinned_source_sha or tx_source_sha != pinned_source_sha:
        raise ValueError("TX source does not match the TX021 preregistered source hash")
    tx_source = tx_source_bytes.decode("utf-8")
    template_source = {
        "mode": "TONEBURST",
        "pulse_count": _cpp_constant(tx_source, "kPulseCount"),
        "on_ms": _cpp_constant(tx_source, "kPulseMs"),
        "gap_ms": _cpp_constant(tx_source, "kGapMs"),
        "hard_deadline_ms": _cpp_constant(tx_source, "kToneburstHardDeadlineMs"),
    }
    if template_source != {
        "mode": "TONEBURST", "pulse_count": PULSE_COUNT,
        "on_ms": PULSE_ON_US // 1000, "gap_ms": PULSE_GAP_US // 1000,
        "hard_deadline_ms": 100,
    }:
        raise ValueError("candidate 4x10ms template differs from the pinned TX firmware")

    return {
        "plan_sha256": plan_sha,
        "run_order_sha256": run_sha,
        "analysis_sha256": analysis_sha,
        "captures": captures,
        "condition_capture_counts": counts,
        "source_pattern": {
            "firmware": "TX 0.1.21",
            "bounded_active_mode": "single RAWBURST_WINDOW",
            "commanded_pulse_ms": 30,
            "sdk_gate_deadline_ms": 100,
            "four_pulse_toneburst_labeled_in_TX021": False,
            "tx_source_path": tx_source_rel,
            "tx_source_sha256": tx_source_sha,
            "candidate_toneburst_constants_from_pinned_source": template_source,
        },
    }


def _pulse_on(time_us: int) -> bool:
    if time_us < 0 or time_us >= PULSE_TOTAL_US:
        return False
    cycle = PULSE_ON_US + PULSE_GAP_US
    pulse_index, phase = divmod(time_us, cycle)
    return pulse_index < PULSE_COUNT and phase < PULSE_ON_US


def _template(row_count: int, tx_start_offset_us: int) -> tuple[int, ...]:
    return tuple(
        int(_pulse_on(BANK_FIRST_OFFSET_US + row * BANK_ROW_PERIOD_US - tx_start_offset_us))
        for row in range(row_count)
    )


def _template_with_edge_lateness(row_count: int, tx_start_offset_us: int,
                                 edge_lateness_us: Sequence[int]) -> tuple[int, ...]:
    """Evaluate source state at each row for bounded late gate transitions.

    tx_start_offset_us is the actual first gate-on edge relative to the bank
    epoch. Later CPU-side gate edges may each lag their nominal offset by up to
    EDGE_LATENESS_BUDGET_US. It is not an RF-edge timestamp model.
    """
    if len(edge_lateness_us) != len(_BASE_EDGE_OFFSETS_US):
        raise ValueError("edge-lateness vector must cover all eight gate transitions")
    lateness = tuple(int(value) for value in edge_lateness_us)
    if any(value < 0 or value > EDGE_LATENESS_BUDGET_US for value in lateness):
        raise ValueError("gate edge lateness is outside the fixed 0..2 ms budget")
    if lateness[0] != 0:
        raise ValueError("first gate-on edge is represented by the searched start phase")
    labels = []
    for row in range(row_count):
        source_time_us = BANK_FIRST_OFFSET_US + row * BANK_ROW_PERIOD_US - tx_start_offset_us
        active = False
        for edge_index, (nominal_us, delayed_us) in enumerate(
                zip(_BASE_EDGE_OFFSETS_US, lateness)):
            if nominal_us + delayed_us > source_time_us:
                break
            active = (edge_index % 2) == 0
        labels.append(int(active))
    return tuple(labels)


def _pearson(values: Sequence[float], labels: Sequence[int]) -> float:
    if len(values) != len(labels) or len(values) < 3:
        raise ValueError("score requires matching arrays with at least three rows")
    if len(set(labels)) != 2:
        raise ValueError("template must include both on and off rows")
    mean_x = math.fsum(values) / len(values)
    mean_y = math.fsum(labels) / len(labels)
    numerator = math.fsum((x - mean_x) * (y - mean_y)
                          for x, y in zip(values, labels))
    denominator_x = math.fsum((x - mean_x) ** 2 for x in values)
    denominator_y = math.fsum((y - mean_y) ** 2 for y in labels)
    if denominator_x <= 0.0 or denominator_y <= 0.0:
        return 0.0
    return numerator / math.sqrt(denominator_x * denominator_y)


def score_bank(q_values: Sequence[float], *, row_period_us: int = BANK_ROW_PERIOD_US,
               first_offset_us: int = BANK_FIRST_OFFSET_US,
               search_min_us: int = SEARCH_MIN_OFFSET_US,
               search_max_us: int = SEARCH_MAX_OFFSET_US,
               search_step_us: int = SEARCH_STEP_US) -> dict[str, Any]:
    """Return max one-sided Pearson code-domain score across fixed phase offsets."""
    if len(q_values) not in BANK_ROW_COUNTS:
        raise ValueError("candidate bank must contain either 31 or 32 rows")
    if any(not math.isfinite(float(value)) for value in q_values):
        raise ValueError("q values must be finite")
    if search_min_us > search_max_us or search_step_us <= 0:
        raise ValueError("invalid fixed phase search")
    deltas = tuple(range(search_min_us, search_max_us + 1, search_step_us))
    if deltas[-1] != search_max_us:
        raise ValueError("phase grid must land exactly on its maximum")
    candidates = []
    for delta in deltas:
        labels = tuple(
            int(_pulse_on(first_offset_us + row * row_period_us - delta))
            for row in range(len(q_values))
        )
        candidates.append({
            "tx_start_offset_us": delta,
            "score_r": _pearson(q_values, labels),
            "on_rows": sum(labels),
            "off_rows": len(labels) - sum(labels),
            "contrast_q": (
                statistics.fmean(value for value, label in zip(q_values, labels) if label)
                - statistics.fmean(value for value, label in zip(q_values, labels) if not label)
            ),
        })
    # A fixed ascending phase order makes ties deterministic.
    best = max(candidates, key=lambda item: item["score_r"])
    return {
        "score_r_max": best["score_r"],
        "best_phase_offset_us": best["tx_start_offset_us"],
        "contrast_q_at_best_phase": best["contrast_q"],
        "on_rows_at_best_phase": best["on_rows"],
        "off_rows_at_best_phase": best["off_rows"],
        "phase_candidates": candidates,
    }


def _q_pools(captures: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {condition: [row for row in captures if row["condition"] == condition]
            for condition in CONDITIONS}


def _sample_capture_distribution(rng: random.Random,
                                 capture: dict[str, Any], row_count: int) -> tuple[float, ...]:
    """Sample only within one capture cluster; rows remain one synthetic bank."""
    q_values = capture["q64"]
    return tuple(rng.choice(q_values) for _ in range(row_count))


def _build_bank(rng: random.Random, row_count: int, *, active_capture: dict[str, Any],
                control_capture: dict[str, Any], labels: Sequence[int]) -> tuple[float, ...]:
    active_values = _sample_capture_distribution(rng, active_capture, row_count)
    control_values = _sample_capture_distribution(rng, control_capture, row_count)
    return tuple(active_values[index] if label else control_values[index]
                 for index, label in enumerate(labels))


def _simulation(captures: list[dict[str, Any]], row_count: int, *,
                seed: int, banks_per_class: int) -> dict[str, Any]:
    rng = random.Random(seed + row_count)
    pools = _q_pools(captures)
    controls = pools["source-off"] + pools["arm-only"]
    active = pools["bounded-active"]
    positive_scores: list[float] = []
    jitter_positive_scores = {key: [] for key in EDGE_LATENESS_SCENARIOS}
    null_scores: dict[str, list[float]] = {
        "source-off": [], "arm-only": [], "bounded-active-stationary": [],
    }
    phase_offsets = tuple(range(SEARCH_MIN_OFFSET_US, SEARCH_MAX_OFFSET_US + 1,
                                SEARCH_STEP_US))
    for _ in range(banks_per_class):
        active_capture = rng.choice(active)
        control_capture = rng.choice(controls)
        true_offset = rng.choice(phase_offsets)
        active_values = _sample_capture_distribution(rng, active_capture, row_count)
        control_values = _sample_capture_distribution(rng, control_capture, row_count)
        labels = _template(row_count, true_offset)
        positive = tuple(active_values[index] if label else control_values[index]
                         for index, label in enumerate(labels))
        positive_scores.append(score_bank(positive)["score_r_max"])
        for scenario, lateness in EDGE_LATENESS_SCENARIOS.items():
            delayed_labels = _template_with_edge_lateness(
                row_count, true_offset, lateness
            )
            delayed_positive = tuple(
                active_values[index] if label else control_values[index]
                for index, label in enumerate(delayed_labels)
            )
            jitter_positive_scores[scenario].append(
                score_bank(delayed_positive)["score_r_max"]
            )

        for condition in ("source-off", "arm-only", "bounded-active"):
            capture = rng.choice(pools[condition])
            null = _sample_capture_distribution(rng, capture, row_count)
            null_key = ("bounded-active-stationary" if condition == "bounded-active"
                        else condition)
            null_scores[null_key].append(score_bank(null)["score_r_max"])

    combined_null = sorted(value for values in null_scores.values() for value in values)
    quantile_index = max(0, min(len(combined_null) - 1,
                                math.ceil(0.99 * len(combined_null)) - 1))
    gate_from_null = combined_null[quantile_index]
    positive_hits = sum(value >= SCORE_GATE for value in positive_scores)
    null_hits = {key: sum(value >= SCORE_GATE for value in values)
                 for key, values in null_scores.items()}
    edge_lateness_results = {}
    for scenario, values in jitter_positive_scores.items():
        hit_count = sum(value >= SCORE_GATE for value in values)
        edge_lateness_results[scenario] = {
            "hit_count_at_same_fixed_gate": hit_count,
            "hit_rate_at_same_fixed_gate": hit_count / banks_per_class,
            "score_quantiles": _quantiles(values),
        }
    return {
        "synthetic_bank_count_per_class": banks_per_class,
        "seed": seed,
        "fixed_score_gate_r": SCORE_GATE,
        "score_gate_source": "engineering screen fixed before active bank data; not fit to physical captures",
        "positive": {
            "hit_count_at_fixed_gate": positive_hits,
            "hit_rate_at_fixed_gate": positive_hits / banks_per_class,
            "score_quantiles": _quantiles(positive_scores),
        },
        "positive_edge_lateness_sensitivity": {
            "actual_first_edge_phase_search_us": [SEARCH_MIN_OFFSET_US,
                                                   SEARCH_MAX_OFFSET_US],
            "subsequent_edge_delay_budget_us": EDGE_LATENESS_BUDGET_US,
            "scenarios": edge_lateness_results,
            "interpretation": (
                "Each scenario uses the same seeded phase, capture pair, and sampled active/control q values "
                "as its nominal positive bank. The phase search stays fixed at +/-5 ms; the score gate remains "
                "r>=0.65. This is a CPU gate-readback schedule sensitivity model, not an RF-edge measurement."
            ),
        },
        "null": {
            key: {
                "hit_count_at_fixed_gate": null_hits[key],
                "hit_rate_at_fixed_gate": null_hits[key] / banks_per_class,
                "score_quantiles": _quantiles(values),
            }
            for key, values in null_scores.items()
        },
        "combined_null_99th_percentile_score": gate_from_null,
        "interpretation": (
            "Synthetic banks resample observed 64-word q distributions with replacement inside one selected "
            "capture per active/control condition. Rows are therefore conditionally independent in this model; "
            "real snapshots may have temporal autocorrelation, drift, or phase-dependent structure that the model "
            "does not represent. Rates are conditional model checks, not empirical physical detection or false-alarm "
            "probabilities. The bank, not a row, is the scored unit; no row-level test count or confidence interval "
            "is reported."
        ),
    }


def _quantiles(values: Sequence[float]) -> dict[str, float]:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        raise ValueError("cannot summarize an empty score collection")

    def at(probability: float) -> float:
        index = round((len(ordered) - 1) * probability)
        return ordered[index]

    return {
        "minimum": ordered[0],
        "p50": at(0.50),
        "p90": at(0.90),
        "p95": at(0.95),
        "p99": at(0.99),
        "maximum": ordered[-1],
    }


def _distribution_summary(captures: list[dict[str, Any]]) -> dict[str, Any]:
    pools = _q_pools(captures)
    summary = {}
    for condition in CONDITIONS:
        per_capture = [
            {
                "sequence": row["sequence"],
                "block": row["block"],
                "q64_mean": row["q64_mean"],
                "q64_median": row["q64_median"],
                "q64_population_sd": row["q64_population_sd"],
                "q64_values_nested_in_capture": list(row["q64"]),
                "payload_sha256": row["payload_sha256"],
            }
            for row in pools[condition]
        ]
        summary[condition] = {
            "capture_count": len(per_capture),
            "independence_unit": "one complete scheduled TX021 capture; its 32 q64 windows are nested",
            "capture_q64_median_range": [
                min(row["q64_median"] for row in per_capture),
                max(row["q64_median"] for row in per_capture),
            ],
            "capture_q64_mean_range": [
                min(row["q64_mean"] for row in per_capture),
                max(row["q64_mean"] for row in per_capture),
            ],
            "captures": per_capture,
        }
    return summary


def analyze_burst_template(repo_root: str | Path, *,
                           simulation_seed: int = SIMULATION_SEED,
                           banks_per_class: int = SIMULATION_BANKS_PER_CLASS
                           ) -> dict[str, Any]:
    if (not isinstance(simulation_seed, int) or isinstance(simulation_seed, bool)
            or not isinstance(banks_per_class, int) or isinstance(banks_per_class, bool)
            or banks_per_class < 100):
        raise ValueError("simulation seed must be integer and banks_per_class at least 100")
    corpus = load_tx021_q_distributions(repo_root)
    captures = corpus["captures"]
    simulations = {}
    for count in BANK_ROW_COUNTS:
        simulations[str(count)] = _simulation(
            captures, count, seed=simulation_seed, banks_per_class=banks_per_class
        )

    offset_coverage = {}
    for row_count in BANK_ROW_COUNTS:
        cases = []
        for delta in range(SEARCH_MIN_OFFSET_US, SEARCH_MAX_OFFSET_US + 1, SEARCH_STEP_US):
            labels = _template(row_count, delta)
            cases.append({
                "tx_start_offset_us": delta,
                "on_rows": sum(labels),
                "off_rows": row_count - sum(labels),
                "pulse_rows": [
                    sum(1 for index in range(row_count)
                        if labels[index] and
                        (BANK_FIRST_OFFSET_US + index * BANK_ROW_PERIOD_US - delta)
                        // (PULSE_ON_US + PULSE_GAP_US) == pulse)
                    for pulse in range(PULSE_COUNT)
                ],
            })
        offset_coverage[str(row_count)] = cases

    return {
        "schema": "sdr8266-rawburst-burst-template-score-study/1",
        "claim_class": "OFFLINE-DERIVED-SYNTHETIC",
        "result": "PASS_FOR_SCORE_IMPLEMENTATION_ONLY",
        "hardware_accessed": False,
        "serial_accessed": False,
        "source_corpus": {
            "plan": {"path": PLAN_REL, "sha256": corpus["plan_sha256"]},
            "run_order": {"path": RUN_REL, "sha256": corpus["run_order_sha256"]},
            "analysis": {"path": ANALYSIS_REL, "sha256": corpus["analysis_sha256"]},
            "capture_count": len(captures),
            "condition_capture_counts": corpus["condition_capture_counts"],
            "capture_level_q64_distributions": _distribution_summary(captures),
            "observed_pattern": corpus["source_pattern"],
            "short_template_is_not_TX021_ground_truth": True,
        },
        "candidate_bank": {
            "snapshot_words": WINDOW_SIZE,
            "row_counts_compared": list(BANK_ROW_COUNTS),
            "first_snapshot_offset_us": BANK_FIRST_OFFSET_US,
            "row_period_us": BANK_ROW_PERIOD_US,
            "last_snapshot_time_us_by_row_count": {
                str(count): BANK_FIRST_OFFSET_US + (count - 1) * BANK_ROW_PERIOD_US
                for count in BANK_ROW_COUNTS
            },
            "source_template": {
                "pattern": "four 10 ms on pulses separated by three 10 ms gaps",
                "total_duration_us": PULSE_TOTAL_US,
                "cpu_gate_edge_offsets_us": list(_BASE_EDGE_OFFSETS_US),
                "planned_post_start_gate_edge_lateness_budget_us": EDGE_LATENESS_BUDGET_US,
                "edge_lateness_scenarios_us": {
                    name: list(values)
                    for name, values in EDGE_LATENESS_SCENARIOS.items()
                },
                "on_intervals_relative_to_source_start_us": [
                    [pulse * (PULSE_ON_US + PULSE_GAP_US),
                     pulse * (PULSE_ON_US + PULSE_GAP_US) + PULSE_ON_US]
                    for pulse in range(PULSE_COUNT)
                ],
                "bank_storage_options": {
                    "31_rows_with_64_word_scratch": {
                        "payload_words": 31 * WINDOW_SIZE,
                        "scratch_words": WINDOW_SIZE,
                        "total_saved_words": 32 * WINDOW_SIZE,
                        "metadata_bytes_at_16_per_row": 31 * 16,
                    },
                    "32_rows_direct_to_final_destination": {
                        "payload_words": 32 * WINDOW_SIZE,
                        "scratch_words": 0,
                        "total_saved_words": 32 * WINDOW_SIZE,
                        "metadata_bytes_at_16_per_row": 32 * 16,
                    },
                },
            },
            "fixed_start_offset_search_us": {
                "minimum": SEARCH_MIN_OFFSET_US,
                "maximum": SEARCH_MAX_OFFSET_US,
                "step": SEARCH_STEP_US,
                "candidate_count": len(range(SEARCH_MIN_OFFSET_US,
                                              SEARCH_MAX_OFFSET_US + 1,
                                              SEARCH_STEP_US)),
            },
            "fixed_score": "maximum Pearson r between q64 rows and the 4x10ms on/off template across the fixed offset grid",
            "fixed_score_gate_r": SCORE_GATE,
            "contrast_q_reported": True,
            "no_q_0_16_short_window_rule": True,
            "q_units": "dimensionless signed-10 code-domain norm; not calibrated RF amplitude or power",
        },
        "offset_coverage": offset_coverage,
        "synthetic_model": {
            "seed": simulation_seed,
            "banks_per_class_per_row_count": banks_per_class,
            "positive_model": "within each synthetic bank, rows assigned on/off are sampled from one selected bounded-active or one selected control capture's 64-word q distribution; phase is uniformly selected from the fixed search offsets",
            "null_models": [
                "one selected source-off capture q distribution for all rows",
                "one selected ARM-only capture q distribution for all rows",
                "one selected bounded-active capture q distribution for all rows (stationary active, no pulse labels)",
            ],
            "bank_is_unit": True,
            "rows_are_independent_trials": False,
            "q_values_sampled_with_replacement_within_each_capture": True,
            "conditional_row_independence_is_a_model_assumption": True,
            "physical_detection_or_false_alarm_probability_claim": False,
            "future_physical_threshold_fit": False,
        },
        "simulation_results": simulations,
        "disposition": {
            "score_choice": "max one-sided Pearson r over offsets -5 to +5 ms in 0.25 ms steps",
            "screen_gate": f"score_r_max >= {SCORE_GATE:.2f}; report paired controls and contrast_q; no q=0.16 threshold",
            "physical_confirmatory_gate": "NOT_JUSTIFIED_FROM_TX021: active rows used one 30 ms window, so they provide no pulse-labeled positives; simulated operating characteristics are conditional model checks only",
            "recommended_next_action": (
                "Use 32x64 direct-destination storage if the compile/map review verifies it. "
                "The added row samples the final pulse and improves ±5 ms edge coverage without exceeding 2,048 saved words. "
                "Freeze this score as exploratory before physical acquisition; do not call a bank PASS from this synthetic study alone."
            ),
        },
        "interpretation_limits": [
            "TX021 active rows are one 30 ms RAWBURST_WINDOW, not the 4x10 ms toneburst; their q64 values are activity distributions only.",
            "TX021 64-word windows are nested within six captures per condition and are not independent trials.",
            "The fixed phase grid accounts only for host/scheduler offset; it does not create a shared RF/sample clock.",
            "The 2 ms edge-lateness stress is relative CPU-side gate-register timing after the first gate edge; it does not observe or bound RF transitions.",
            "With-replacement q64 resampling makes synthetic rows conditionally independent; temporal autocorrelation and drift may make real score distributions wider.",
            "The short bank receives 32 sparse 64-word snapshots, not continuous coverage of the 70 ms source interval.",
            "ARM-only remains PHY-prepared gate-off and is not verified RF-off.",
            "No absolute sample clock, carrier, amplitude, power, spectrum, ambient RF or compliance claim is supported.",
        ],
    }
