"""Independent standard-library audit of the draft E4 Board-C v2 plan.

This reader only parses a plan JSON file. It does not import production SDR
code, open serial ports, access hardware, or enable physical execution.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = ROOT / "research/receiver-inference-002/e4-board-c-replication-draft-plan.json"
PINNED_PLAN_FILE_SHA256 = "de18d57aea21a74fd33b07aac17b618c2032155552cb7b3f22ad0abb1cb0af01"
SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-draft"
EXPECTED_ROLES = {
    "receiver_board": "Board C",
    "source_board": "Board B",
    "idle_board": "Board A",
}
EXPECTED_STATIONS = {"Board A": "left", "Board B": "middle", "Board C": "right"}
EXPECTED_FRAMES = {
    0: "55d301a5f5",
    1: "55d3023c0c",
    2: "55d3039646",
}
EXPECTED_PROFILES = {
    "Board A": {
        "role": "idle",
        "original": {
            "firmware": "sdr8266-rawburst", "version": "0.1.3",
            "cpu_mhz": 80, "serial_baud": 115200,
            "app_image_sha256": "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde",
        },
        "session": {
            "firmware": "sdr8266-rawburst", "version": "0.1.3",
            "cpu_mhz": 80, "serial_baud": 115200,
            "app_image_sha256": "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde",
            "flash_write_allowed": False, "radio_state": "off throughout",
        },
    },
    "Board B": {
        "role": "source",
        "original": {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "cpu_mhz": 80, "serial_baud": 115200,
            "app_image_sha256": "b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c",
        },
        "session": {
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.16",
            "cpu_mhz": 80, "serial_baud": 115200,
            "app_image_sha256": "5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34",
        },
    },
    "Board C": {
        "role": "receiver",
        "original": {
            "firmware": "sdr8266-rawburst", "version": "0.1.5",
            "cpu_mhz": 160, "serial_baud": 460800,
            "app_image_sha256": "85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf",
        },
        "session": {
            "firmware": "sdr8266-rx-iqest", "version": "0.1.10",
            "cpu_mhz": 80, "serial_baud": 115200,
            "app_image_sha256": "981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359",
        },
    },
}
EXPECTED_ALIGNED_COUPLING = {
    "status": "secondary outcome; Board A discovery is EXPLORATORY_POSTHOC",
    "observable_pairing": "E4[n] with CF32[4n] from the hash-bound E4 metadata stride of 4; no lag, timing, or feature search",
    "per_capture_statistic": "Pearson r(log1p(E4[n]), log1p(|CF32[4n]|^2)) over exactly 1024 paired values",
    "pair_statistic": "Fisher-z(active correlation) minus Fisher-z(matched-off correlation)",
    "aggregate": "report all 36 records and 18 matched pairs; show overall, profile, and block summaries",
    "randomization": "all 8000 balanced within-profile assignments; choose 3 active-first pairs of 6 for each of 3 profiles; one-sided upper tail; count ties within 1e-12; design-based inference requires recorded pre-capture randomized seed provenance",
    "interpretation": "Board A values are post-hoc discovery only; a future Board C result is a separate predeclared secondary sample-domain estimator-output association, not E4 register semantics, calibrated RF power, coherence, message recovery, or a replacement for any primary gate",
}
EXPECTED_FIXED_LAG_SPECIFICITY = {
    "status": "RETROSPECTIVE_DESCRIPTIVE_ONLY for Board A; fixed non-gating diagnostic for a future Board C session",
    "iq_output_offsets": [0, 1, 2, 3, 4, 16, 64, 256],
    "pairing": "E4[n] with CF32[4n+delta] only where the fixed index is in range; discard overflow pairs; no wrap, lag maximization, timing fit, or feature search",
    "per_capture_statistic": "Pearson r(log1p(E4[n]), log1p(|CF32[4n+delta]|^2)) over every valid pair for each fixed delta",
    "summary": "report valid pair counts, per-capture correlations, paired Fisher-z(active minus matched-off) differences, and descriptive profile/block summaries at every delta; compute no p-values",
    "interpretation": "lag persistence is temporal-specificity evidence only; adjacent offsets are dependent and may reflect a shared slow envelope or changing acquisition state; this diagnostic cannot establish direct estimator coupling, E4 physical meaning, calibrated RF output, or modify any primary gate",
}
EXPECTED_SEED_PROVENANCE = {
    "status": "FIXED_DETERMINISTIC_DRAFT_FIXTURE_NOT_RANDOM_DRAW",
    "purpose": "reproduce only this DRAFT_NOT_EXECUTABLE offline schedule",
    "seed_domain": "uniform nonzero uint32 in 1..2^32-1; xorshift32 seed zero is invalid",
    "physical_execution_requirement": (
        "After method and analysis freeze and before provisioning or capture, draw exactly four bytes from the host OS CSPRNG "
        "and interpret them as an unsigned big-endian uint32; reject and record each zero draw, accept the first nonzero value, "
        "and do not use modulo reduction. Record all raw draws, the accepted seed, tool, UTC timestamp, host/runtime, frozen "
        "method and generator hashes, and the resulting schedule and full-plan hashes in a pre-capture receipt; regenerate "
        "and review a new executable plan."
    ),
    "without_recorded_draw": (
        "report assignment enumeration as a conditional/model-based fraction, not an exact design-based p-value"
    ),
}


class PlanAuditError(ValueError):
    """The draft plan is internally inconsistent with its preregistration."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PlanAuditError(message)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _canonical_sha256(value: Any) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _ordered_json_sha256(value: Any) -> str:
    """Match the plan generator's compact JSON.stringify schedule digest."""
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=False, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _check_profile_profiles(plan: dict[str, Any]) -> dict[str, Any]:
    profiles = plan.get("role_profiles")
    _require(isinstance(profiles, dict) and set(profiles) == set(EXPECTED_PROFILES),
             "role_profiles must contain exactly Board A, Board B and Board C")
    summary: dict[str, Any] = {}
    for board, expected in EXPECTED_PROFILES.items():
        actual = profiles[board]
        _require(isinstance(actual, dict), f"{board} role profile must be an object")
        _require(actual.get("role") == expected["role"], f"{board} has the wrong role")
        for phase in ("original", "session"):
            observed = actual.get(phase)
            _require(isinstance(observed, dict), f"{board} {phase} profile is missing")
            for field, value in expected[phase].items():
                _require(observed.get(field) == value,
                         f"{board} {phase} {field} differs from the audited profile")
            _require(_is_sha256(observed.get("app_image_sha256")),
                     f"{board} {phase} app image identity is not a SHA-256")
        summary[board] = {
            "role": expected["role"],
            "original": {key: profiles[board]["original"][key] for key in expected["original"]},
            "session": {key: profiles[board]["session"][key] for key in expected["session"]},
        }
    return summary


def _check_schedule(plan: dict[str, Any]) -> dict[str, Any]:
    schedule = plan.get("schedule")
    _require(isinstance(schedule, list) and len(schedule) == 36,
             "schedule must contain exactly 36 rows")
    declared_hash = plan.get("schedule_sha256")
    _require(_is_sha256(declared_hash), "declared schedule hash must be lowercase SHA-256")
    ordered_hash = _ordered_json_sha256(schedule)
    _require(declared_hash == ordered_hash,
             "declared schedule hash does not match the compact ordered schedule")

    design = plan.get("design")
    _require(isinstance(design, dict), "design must be an object")
    _require(design.get("blocks") == [1, 2, 3, 4, 5, 6], "design blocks must be 1 through 6")
    _require(design.get("profiles") == [0, 1, 2], "design profiles must be 0, 1 and 2")
    _require(design.get("matched_pairs") == 18 and design.get("captures") == 36,
             "design must declare 18 pairs and 36 captures")

    orders = design.get("profile_order_by_block")
    _require(isinstance(orders, list) and len(orders) == 6,
             "design must list one profile order for each of six blocks")
    expected_order_by_block: dict[int, list[int]] = {}
    for expected_block, item in enumerate(orders, start=1):
        _require(isinstance(item, dict), "profile order entry must be an object")
        block = item.get("block")
        order = item.get("profile_order")
        _require(block == expected_block, "profile-order blocks must be ordered 1 through 6")
        _require(isinstance(order, list) and len(order) == 3
                 and all(isinstance(value, int) and not isinstance(value, bool) for value in order)
                 and set(order) == {0, 1, 2}, f"block {block} order must be a profile permutation")
        expected_order_by_block[block] = order
    _require(len({tuple(order) for order in expected_order_by_block.values()}) == 6,
             "all six distinct profile permutations must occur once")

    grouped: dict[str, list[dict[str, Any]]] = {}
    seen_ids: set[str] = set()
    pair_first_order: dict[str, bool] = {}
    active_first_by_profile: dict[int, int] = {profile: 0 for profile in range(3)}
    for sequence, row in enumerate(schedule, start=1):
        _require(isinstance(row, dict), f"schedule row {sequence} must be an object")
        _require(row.get("sequence") == sequence, f"schedule row {sequence} has wrong sequence")
        capture_id = row.get("capture_id")
        _require(isinstance(capture_id, str) and capture_id not in seen_ids,
                 "capture IDs must be nonempty and unique")
        seen_ids.add(capture_id)
        block, profile = row.get("block"), row.get("profile")
        _require(isinstance(block, int) and not isinstance(block, bool) and 1 <= block <= 6,
                 f"{capture_id} has invalid block")
        _require(block == (sequence - 1) // 6 + 1,
                 "all six rows for each block must remain contiguous in block order")
        _require(isinstance(profile, int) and not isinstance(profile, bool) and profile in {0, 1, 2},
                 f"{capture_id} has invalid profile")
        role = row.get("role")
        _require(role in {"active", "off"}, f"{capture_id} has invalid role")
        pair_id = row.get("pair_id")
        _require(pair_id == f"b{block:02d}-p{profile}", f"{capture_id} has unexpected pair ID")
        expected_capture = f"e4c-b{block:02d}-p{profile}-{'on' if role == 'active' else 'off'}"
        _require(capture_id == expected_capture, f"{capture_id} does not match its row role")
        expected_frame = EXPECTED_FRAMES[profile] if role == "active" else None
        _require(row.get("expected_frame_hex") == expected_frame,
                 f"{capture_id} expected frame does not match its profile and role")
        pair_index = row.get("pair_index_in_block")
        _require(isinstance(pair_index, int) and not isinstance(pair_index, bool)
                 and 1 <= pair_index <= 3, f"{capture_id} has invalid pair index")
        active_first = row.get("active_first")
        _require(isinstance(active_first, bool), f"{capture_id} active_first must be boolean")
        if pair_id in pair_first_order:
            _require(pair_first_order[pair_id] is active_first,
                     f"{pair_id} rows disagree on within-pair order")
        else:
            pair_first_order[pair_id] = active_first
        if role == "active" and active_first:
            active_first_by_profile[profile] += 1
        grouped.setdefault(pair_id, []).append(row)

    _require(len(grouped) == 18, "schedule must contain exactly 18 matched pairs")
    cells: set[tuple[int, int]] = set()
    for pair_id, rows in grouped.items():
        _require(len(rows) == 2 and {row["role"] for row in rows} == {"active", "off"},
                 f"{pair_id} must contain one active and one off row")
        active = next(row for row in rows if row["role"] == "active")
        off = next(row for row in rows if row["role"] == "off")
        _require(active["block"] == off["block"] and active["profile"] == off["profile"],
                 f"{pair_id} active/off rows must share profile and block")
        _require(active["pair_index_in_block"] == off["pair_index_in_block"],
                 f"{pair_id} active/off rows must share pair index")
        _require(active["active_first"] is (active["sequence"] < off["sequence"]),
                 f"{pair_id} active_first does not match row order")
        cell = (active["block"], active["profile"])
        _require(cell not in cells, f"duplicate profile/block pair: {cell}")
        cells.add(cell)
    _require(cells == {(block, profile) for block in range(1, 7) for profile in range(3)},
             "schedule must contain exactly one pair for every profile/block cell")

    for block in range(1, 7):
        profiles_in_order = []
        for pair_index in range(1, 4):
            candidates = [rows[0] for rows in grouped.values()
                          if rows[0]["block"] == block and rows[0]["pair_index_in_block"] == pair_index]
            _require(len(candidates) == 1, f"block {block} must have three ordered pairs")
            profiles_in_order.append(candidates[0]["profile"])
        _require(profiles_in_order == expected_order_by_block[block],
                 f"block {block} schedule order differs from design")
    _require(all(count == 3 for count in active_first_by_profile.values()),
             "each profile must have exactly three active-first pairs")

    randomization = plan.get("randomization")
    _require(isinstance(randomization, dict), "randomization must be an object")
    _require(randomization.get("seed_provenance") == EXPECTED_SEED_PROVENANCE,
             "draft seed must be labeled as a fixture with a pre-capture random-draw requirement")
    _require(randomization.get("generator") == "xorshift32 with rejection-sampled Fisher-Yates",
             "unexpected deterministic randomization generator")
    _require(randomization.get("within_pair_order_test") == (
                 "secondary one-sided sharp-null enumeration over the 20 choose(6,3) active-first allocations per profile; "
                 "exact design-based inference requires recorded pre-capture randomized seed provenance"
             ), "within-pair inference must depend on recorded seed provenance")
    _require(randomization.get("primary_profile_test") == (
                 "two one-sided sharp-null enumerations over the same 6! assignments of six distinct profile permutations to blocks: "
                 "active mean correct-minus-best-wrong margin and active-minus-off mean margin; exact design-based inference requires "
                 "recorded pre-capture randomized seed provenance; ties count and both gates must pass"
             ), "profile randomization inference must depend on recorded seed provenance")
    _require(randomization.get("profile_order_assignment_count") == 720,
             "primary profile-order test must enumerate 720 assignments")
    _require(randomization.get("within_pair_order_assignment_count") == 8000,
             "secondary within-pair test must enumerate 8,000 assignments")
    _require(randomization.get("constrained_active_first_counts_by_profile")
             == {"0": 3, "1": 3, "2": 3},
             "randomization must preregister three active-first pairs per profile")

    return {
        "row_count": len(schedule),
        "matched_pairs": len(grouped),
        "unique_profile_permutations": 6,
        "active_first_pairs_by_profile": {str(key): value for key, value in active_first_by_profile.items()},
        "off_first_pairs_by_profile": {str(key): 6 - value for key, value in active_first_by_profile.items()},
        "declared_schedule_sha256": declared_hash,
        "ordered_schedule_sha256": ordered_hash,
        "canonical_schedule_sha256": _canonical_sha256(schedule),
    }


def audit_plan(plan: Any) -> dict[str, Any]:
    _require(isinstance(plan, dict), "plan root must be a JSON object")
    _require(plan.get("schema") == SCHEMA, "unexpected plan schema")
    _require(plan.get("claim_class") == "DRAFT_PREREGISTRATION_NO_HARDWARE",
             "plan must remain a no-hardware preregistration draft")
    _require(plan.get("draft_status") == "DRAFT_NOT_EXECUTABLE",
             "plan must remain explicitly non-executable")
    _require(plan.get("physical_operations") == "NOT_RUN"
             and plan.get("hardware_accessed") is False
             and plan.get("radio_emission") is False,
             "draft must claim no hardware or RF operation")
    enforcement = plan.get("draft_enforcement")
    _require(isinstance(enforcement, dict)
             and enforcement.get("physical_execution_permitted_from_this_artifact") is False
             and enforcement.get("state") == "NOT_ENFORCED",
             "draft enforcement must deny execution and disclose that enforcement is not yet implemented")
    _require(plan.get("experiment_id") == "E4-BOARD-C-REPLICATION-001",
             "unexpected experiment identifier")

    roles = plan.get("roles")
    _require(isinstance(roles, dict), "roles must be an object")
    for field, expected in EXPECTED_ROLES.items():
        _require(roles.get(field) == expected, f"roles.{field} must be {expected}")
    _require(roles.get("station_by_board") == EXPECTED_STATIONS,
             "station map must be A-left, B-middle, C-right")
    profile_summary = _check_profile_profiles(plan)

    protocol = plan.get("fixed_protocol")
    _require(isinstance(protocol, dict), "fixed_protocol must be an object")
    geometry = protocol.get("geometry")
    _require(isinstance(geometry, dict), "fixed geometry must be an object")
    _require(geometry.get("station_aliases") == {"left": "Board A", "middle": "Board B", "right": "Board C"},
             "geometry station aliases differ from the physical board map")
    _require(geometry.get("antenna_center_spacing_cm") == 31,
             "antenna-centre spacing must remain the confirmed 31 cm")
    _require(geometry.get("pcb_edge_gap_cm") == 29,
             "PCB edge gap must remain the confirmed 29 cm")
    _require(geometry.get("antenna_traces_same_direction") is True
             and geometry.get("boards_face") == "down",
             "antenna orientation and board face must remain fixed")
    _require("Board C" in protocol.get("receiver", "")
             and "Board B" in protocol.get("source", "")
             and "Board A" in protocol.get("idle_board", ""),
             "fixed protocol role descriptions must match A-idle/B-source/C-receiver")
    _require(protocol.get("frames") == {str(key): value for key, value in EXPECTED_FRAMES.items()},
             "fixed protocol frame profiles differ from the audited payloads")
    _require(protocol.get("analysis_receiver_options") == {
        "aperture": 0.6, "minimumScore": 0.65, "clockRange": 0.03, "clockSteps": 61,
    }, "fixed receiver-analysis options differ from the existing registered method")

    secondary = plan.get("secondary_reporting")
    _require(isinstance(secondary, dict)
             and secondary.get("aligned_e4_cf32_energy_coupling") == EXPECTED_ALIGNED_COUPLING,
             "aligned E4/CF32 secondary statistic differs from the registered definition")
    _require(isinstance(secondary, dict)
             and secondary.get("fixed_lag_specificity") == EXPECTED_FIXED_LAG_SPECIFICITY,
             "fixed-lag E4/CF32 secondary definition differs from the registered offsets")

    _require(plan.get("seed") == 20261204, "draft seed differs from the fixed 20261204 fixture seed")
    _require(_is_sha256(plan.get("reference_template_sha256")),
             "reference template identity must be a SHA-256")
    schedule_summary = _check_schedule(plan)
    return {
        "result": "PASS",
        "audit_scope": "offline draft-plan structure only",
        "physical_readiness": "NOT_READY_DRAFT",
        "schema": SCHEMA,
        "draft_status": plan["draft_status"],
        "claim_class": plan["claim_class"],
        "canonical_plan_sha256": _canonical_sha256(plan),
        "role_profiles": profile_summary,
        "roles": {**EXPECTED_ROLES, "station_by_board": EXPECTED_STATIONS},
        "geometry": {
            "antenna_center_spacing_cm": geometry["antenna_center_spacing_cm"],
            "pcb_edge_gap_cm": geometry["pcb_edge_gap_cm"],
        },
        "schedule": schedule_summary,
        "session_baud_transition": {
            "Board C original_rawburst": "160 MHz / 460800 baud",
            "Board C session_receiver": "80 MHz / 115200 baud",
            "restoration_requires": "return to 160 MHz / 460800 baud before final original INFO check",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", nargs="?", type=Path, default=DEFAULT_PLAN,
                        help="draft plan JSON (defaults to the checked-in Board C plan)")
    args = parser.parse_args(argv)
    try:
        raw = args.plan.read_bytes()
        normalized_raw = raw.replace(b"\r\n", b"\n")
        _require(hashlib.sha256(normalized_raw).hexdigest() == PINNED_PLAN_FILE_SHA256,
                 "plan file does not match the frozen preregistration identity")
        plan = json.loads(raw.decode("utf-8"))
        result = audit_plan(plan)
        result["raw_plan_file_sha256"] = hashlib.sha256(normalized_raw).hexdigest()
        print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, PlanAuditError, TypeError, ValueError) as exc:
        print(json.dumps({"result": "FAIL", "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
