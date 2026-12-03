#!/usr/bin/env python3
"""Freeze a balanced, identity-bound A/C replay of the fixed TX021 q screen."""

from __future__ import annotations

import argparse
import copy
import json
import random
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import preregister_tx021_source_attribution as tx021  # noqa: E402

SCHEMA = "sdr8266-tx022-matched-receivers-preregistration/1"
RUN_SCHEMA = "sdr8266-tx022-matched-receivers-run-order/1"
INSTALL_SCHEMA = "sdr8266-tx022-matched-receivers-installation/1"
RESTORE_SCHEMA = "sdr8266-tx022-matched-receivers-restoration/1"
EVIDENCE_PARENT = Path("evidence/physical/tx022-matched-receivers-20261201")
GEOMETRY_TRANSFER_PARENT = Path("evidence/physical/tx022-geometry-transfer-20261203")
GEOMETRY_SETUP_SCHEMA = "sdr8266-tx022-geometry-transfer-setup/1"
SEED_LENGTH = tx021.SEED_LENGTH
ROUND_TEMPLATES = (
    ("A", {
        "A": ("source-off", "arm-only", "bounded-active"),
        "C": ("bounded-active", "arm-only", "source-off"),
    }),
    ("C", {
        "C": ("arm-only", "bounded-active", "source-off"),
        "A": ("source-off", "bounded-active", "arm-only"),
    }),
    ("A", {
        "A": ("arm-only", "bounded-active", "source-off"),
        "C": ("source-off", "bounded-active", "arm-only"),
    }),
    ("C", {
        "C": ("arm-only", "source-off", "bounded-active"),
        "A": ("bounded-active", "source-off", "arm-only"),
    }),
)
SOURCE_FILES = (
    "tools/preregister_tx022_matched_receivers.py",
    "tools/run_tx022_matched_receivers.py",
    "tools/analyze_tx022_matched_receivers.py",
    "tools/verify_tx022_matched_receivers.py",
    "research/tx022-matched-receivers-design-20261201.md",
    "research/tx022-prior-art-metastudy-20261201.md",
)

ARTIFACT_SPECS = {
    "target_A": {
        "image_file": "dist/rawburst-0.1.9/sdr8266-rx-rawburst-raw32-prepare-go-0.1.9.bin",
        "receipt_file": "evidence/build/rx-rawburst-raw32-prepare-go-0.1.9.json",
        "image_sha256": "286BE1F0B2B2C865514E197F9D57E08699F5DAEA68B14DEE5FB4E1A645D1F39C",
    },
    "target_B": dict(tx021.ARTIFACT_SPECS["target_B"]),
    "target_C": dict(tx021.ARTIFACT_SPECS["target_C"]),
    "restore_A": {
        "image_file": "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "receipt_file": "evidence/build/rx-rawburst-0.1.3.json",
        "image_sha256": "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE",
    },
    "restore_B": dict(tx021.ARTIFACT_SPECS["restore_B"]),
    "restore_C": dict(tx021.ARTIFACT_SPECS["restore_C"]),
}


def _validate_seed(seed_hex: str) -> None:
    if (not isinstance(seed_hex, str) or len(seed_hex) != SEED_LENGTH or
            any(char not in "0123456789ABCDEF" for char in seed_hex)):
        raise ValueError("seed must be exactly 16 uppercase hexadecimal characters")


def expected_schedule(seed_hex: str,
                      receiver_identities: dict[str, str] | None = None
                      ) -> list[dict[str, Any]]:
    """Return a 24-row four-round A/C crossover with balanced receiver order."""
    _validate_seed(seed_hex)
    rng = random.Random(int(seed_hex, 16))
    rounds = list(enumerate(ROUND_TEMPLATES, start=1))
    rng.shuffle(rounds)
    rows: list[dict[str, Any]] = []
    nonce_values: set[str] = set()
    sequence = 0

    for pair_block, (_round_id, (first, orders)) in enumerate(rounds, start=1):
        receiver_order = (first, "C" if first == "A" else "A")
        for receiver_order_position, receiver_alias in enumerate(receiver_order, start=1):
            order = orders[receiver_alias]
            for condition_position, condition in enumerate(order, start=1):
                sequence += 1
                nonce = f"{rng.getrandbits(32):08X}"
                while nonce in nonce_values:
                    nonce = f"{rng.getrandbits(32):08X}"
                nonce_values.add(nonce)
                row: dict[str, Any] = {
                    "sequence": sequence,
                    "block": pair_block,
                    "permutation": list(order),
                    "position_in_block": condition_position,
                    "condition_position_in_receiver_block": condition_position,
                    "receiver_order_position": receiver_order_position,
                    "receiver_alias": receiver_alias,
                    "condition": condition,
                    "prefill": "5AA",
                    "nonce": nonce,
                    "payload": (
                        f"captures/capture-{sequence:02d}-{receiver_alias}-{condition}.raw32"),
                    "channel": 1,
                    "sample_count": tx021.SAMPLE_COUNT,
                    "sample_rate_hz_user_supplied": 40_000_000,
                    "source_alias": "B",
                }
                if receiver_identities is not None:
                    row["receiver_identity_sha256"] = receiver_identities[receiver_alias]
                    row["source_identity_sha256"] = receiver_identities["B"]
                rows.append(row)
    return rows


def _round_id_for_block(rows: list[dict[str, Any]], pair_block: int) -> int:
    members = [row for row in rows if row.get("block") == pair_block]
    if len(members) != 6:
        raise ValueError(f"pair block {pair_block} must contain six ordered captures")
    first_alias = members[0].get("receiver_alias")
    first_order = tuple(row.get("condition") for row in members[:3])
    for round_id, (expected_first, orders) in enumerate(ROUND_TEMPLATES, start=1):
        if first_alias == expected_first and first_order == orders[expected_first]:
            return round_id
    raise ValueError(f"pair block {pair_block} does not match a frozen TX022 round template")


def validate_schedule(rows: list[dict[str, Any]]) -> None:
    if len(rows) != 24 or len({row.get("sequence") for row in rows}) != 24:
        raise ValueError("TX022 schedule must contain 24 unique global sequences")
    if len({row.get("payload") for row in rows}) != 24:
        raise ValueError("TX022 schedule payload paths must be unique")
    if len({row.get("nonce") for row in rows}) != 24:
        raise ValueError("TX022 schedule nonces must be unique")
    first_aliases = [rows[index * 6].get("receiver_alias") for index in range(4)]
    if first_aliases.count("A") != 2 or first_aliases.count("C") != 2:
        raise ValueError("TX022 schedule must balance receiver-first order two/two")
    for alias in "AC":
        members = [row for row in rows if row.get("receiver_alias") == alias]
        if len(members) != 12:
            raise ValueError(f"Board {alias} must have exactly 12 scheduled rows")
        if any(sum(row.get("condition") == condition for row in members) != 4
               for condition in tx021.CONDITIONS):
            raise ValueError(f"Board {alias} must have four rows per source condition")
        for condition in tx021.CONDITIONS:
            positions = {row.get("condition_position_in_receiver_block")
                         for row in members if row.get("condition") == condition}
            if positions != {1, 2, 3}:
                raise ValueError(f"Board {alias} {condition} must appear in every within-block position")
        for control in ("source-off", "arm-only"):
            before = after = 0
            for block in range(1, 5):
                group = sorted((row for row in members if row["block"] == block),
                               key=lambda row: row["condition_position_in_receiver_block"])
                positions = {row["condition"]: row["condition_position_in_receiver_block"]
                             for row in group}
                if set(positions) != set(tx021.CONDITIONS):
                    raise ValueError(f"Board {alias} pair block {block} is incomplete")
                if positions["bounded-active"] < positions[control]:
                    before += 1
                else:
                    after += 1
            if before != 2 or after != 2:
                raise ValueError(
                    f"Board {alias} bounded-active order against {control} must be two/two")


def _artifact_record(root: Path, key: str, spec: dict[str, str]) -> dict[str, Any]:
    image = tx021._repo_file(spec["image_file"], root)
    receipt = tx021._repo_file(spec["receipt_file"], root)
    build_receipt = tx021._read_json(receipt)
    if (build_receipt.get("result") != "PASS" or
            build_receipt.get("image_header_and_checksum") != "PASS" or
            build_receipt.get("sha256") != spec["image_sha256"] or
            build_receipt.get("bytes") != image.stat().st_size or
            tx021._sha256(image) != spec["image_sha256"]):
        raise ValueError(f"{key} image/build receipt does not match its pinned artifact")
    return {**spec, "bytes": image.stat().st_size,
            "receipt_sha256": tx021._sha256(receipt)}


def _geometry_observation_record(path: Path, root: Path) -> dict[str, Any]:
    observation_path = Path(path).resolve()
    try:
        observation_path.relative_to(root)
    except ValueError as exc:
        raise ValueError("station observation must be inside this repository") from exc
    if not observation_path.is_file():
        raise ValueError("station observation file is missing")
    observation = tx021._read_json(observation_path)
    if observation.get("schema") != GEOMETRY_SETUP_SCHEMA:
        raise ValueError("station observation has an unsupported schema")
    if observation.get("status") != "CONFIRMED_LAYOUT_WITH_UNKNOWN_CABLE_DETAILS":
        raise ValueError("station observation must label unknown cable details explicitly")
    layout = observation.get("layout")
    expected_layout = {
        "position_map": {"left": "A", "middle": "B", "right": "C"},
        "antenna_center_spacing_cm": 31,
        "pcb_edge_gap_cm": 29,
        "antenna_traces_same_direction": True,
        "boards_face_down": True,
        "ceiling": "artexed gypsum board",
        "curtain_rail": {
            "material": "steel tube",
            "distance_cm": 20,
            "distance_reference": "below board row",
        },
    }
    if layout != expected_layout:
        raise ValueError("station observation does not match the operator-confirmed layout")
    identity_assignment = observation.get("identity_assignment")
    expected_assignment = {
        "method": "operator unplugged and reconnected the boards left-to-right, then assigned A/B/C by position",
        "aliases_by_position": {"left": "A", "middle": "B", "right": "C"},
        "usb_endpoint_hash_scope": "host USB endpoint path, not a unique bridge or ESP8266 board",
    }
    if identity_assignment != expected_assignment:
        raise ValueError("station observation does not bind the operator-confirmed positional aliases")
    cable_handling = observation.get("cable_handling")
    if not isinstance(cable_handling, dict) or cable_handling.get("hold_as_found") is not True:
        raise ValueError("station observation must freeze cable routes and load state as found")
    if cable_handling.get("stop_if_route_or_load_changes") is not True:
        raise ValueError("station observation must stop if a cable route or load state changes")
    relative = observation_path.relative_to(root).as_posix()
    return {
        "file": relative,
        "sha256": tx021._sha256(observation_path),
        "schema": GEOMETRY_SETUP_SCHEMA,
        "status": observation["status"],
        "layout": layout,
        "identity_assignment": identity_assignment,
        "cable_handling": cable_handling,
    }


def _geometry_identity_reassignment_policy(
        current: dict[str, str], archived: dict[str, str]) -> str:
    if current == archived:
        return "archived-endpoint-map-unchanged"
    reviewed_position_replug = {
        "A": archived["A"],
        "B": archived["C"],
        "C": archived["B"],
    }
    if current == reviewed_position_replug:
        return "operator-position-replug-b-c-endpoint-exchange"
    raise ValueError(
        "geometry plan only allows the documented B/C endpoint exchange from the operator's position replug")


def build_plan(preflight_dir: Path, *, seed_hex: str,
               now_utc: datetime | None = None,
               repo_root: Path = ROOT,
               station_observation_path: Path | None = None) -> dict[str, Any]:
    _validate_seed(seed_hex)
    root = Path(repo_root).resolve()
    created = datetime.now(timezone.utc) if now_utc is None else now_utc
    if created.tzinfo is None or created.utcoffset() is None:
        raise ValueError("now_utc must be timezone-aware")
    created = created.astimezone(timezone.utc)

    root = Path(repo_root).resolve()
    observation = (_geometry_observation_record(station_observation_path, root)
                   if station_observation_path is not None else None)

    # Reuse TX021's strict status-only A/B/C profile checks. A fingerprint
    # reassignment is enabled only when a hash-bound station observation
    # records the operator's position-based unplug/replug alias assignment.
    plan = tx021.build_plan(preflight_dir, seed_hex=seed_hex,
                            now_utc=created, repo_root=root,
                            allow_operator_reassignment=observation is not None)
    preflight_created = datetime.fromisoformat(
        str(plan["preflight_collection"]["created_utc"]).replace("Z", "+00:00"))
    preflight_age = (created - preflight_created.astimezone(timezone.utc)).total_seconds()
    if preflight_age < -300:
        raise ValueError("preflight timestamp is more than five minutes after plan creation")
    if preflight_age > 30 * 60:
        raise ValueError("fresh status-only A/B/C preflight is older than 30 minutes at plan freeze")
    stamp = created.strftime("%Y%m%dT%H%M%SZ")
    evidence_parent = (GEOMETRY_TRANSFER_PARENT if station_observation_path is not None
                       else EVIDENCE_PARENT)
    run_root = evidence_parent / f"run-{stamp}-{seed_hex}"
    plan["schema"] = SCHEMA
    plan["mission"] = "SDR8266-RX-002"
    plan["outputs"] = {
        "root": run_root.as_posix(),
        "preregistration": (run_root / "preregistration.json").as_posix(),
        "installation": (run_root / "installation.json").as_posix(),
        "run_order": (run_root / "run-order.json").as_posix(),
        "analysis": (run_root / "analysis.json").as_posix(),
        "verification": (run_root / "independent-verification.json").as_posix(),
        "restoration": (run_root / "restoration.json").as_posix(),
    }
    plan["artifacts"] = {
        key: _artifact_record(root, key, spec)
        for key, spec in ARTIFACT_SPECS.items()
    }
    plan["device_scope"].update({
        "board_A": "RAWBURST 0.1.9 receiver at 80 MHz / 115200; exact prior 0.1.3 app-image restoration required",
        "board_B": "same bounded TX 0.1.21 source, restored to TX 0.1.18",
        "board_C": "RAWBURST 0.1.9 receiver at 80 MHz / 115200; exact prior 0.1.5 app-image restoration required",
    })
    plan["installation_order"] = ["A", "C", "B"]
    plan["preflight_collection"]["age_seconds_at_freeze"] = max(0.0, preflight_age)
    plan["implementation_file_sha256"] = {
        relative: tx021._source_sha256(tx021._repo_file(relative, root))
        for relative in (*tx021.IMPLEMENTATION_FILES, *SOURCE_FILES)
    }
    identities = plan["device_scope"]["usb_identity_sha256_by_alias"]
    schedule = expected_schedule(seed_hex, identities)
    validate_schedule(schedule)
    plan["prior_art"] = copy.deepcopy(plan["prior_art"])
    plan["prior_art"].update({
        "matched_receiver_history": [
            {
                "reference": "evidence/physical/esp8266-raw32-matched-receivers-20261130/run-001; RAWBURST 0.1.7 six-capture A/C sentinel batch",
                "result": "DESCRIPTIVE_ONLY",
                "limit": "Both receivers had active source windows only; no source-off sham, so it cannot validate source attribution or fixed q=0.16.",
            },
            {
                "reference": "evidence/physical/esp8266-matched-rx-replication-20261130/run-001; RAWBURST 0.1.5 / 160 MHz / 460800 phase-slope campaign",
                "result": "INCONCLUSIVE for phase-slope reproducibility",
                "limit": "It used a different firmware, clock, baud, +12 setting, and phase-slope endpoint; it is not a q=0.16 validation. Board A's response remains a reason to score each board separately.",
            },
            {
                "reference": "evidence/physical/tx021-source-state-20261201/run-20261201T112958Z-AE1BF552D4F254B4/analysis.json",
                "result": "PASS on Board C; preceding same-day session",
                "limit": "The present protocol adds Board A and tests transfer across two receivers; the earlier C rows remain prior evidence, not rows in this schedule.",
            },
            {
                "reference": "research/tx022-prior-art-metastudy-20261201.md",
                "result": "24-row four-round schedule recommended",
                "limit": "The schedule balances active-versus-control precedence and A/C first order 2:2, but does not cover every condition permutation or every directed adjacent transition equally. Carryover outside the fixed-threshold screen is not an endpoint.",
            },
        ],
        "experiment_relation": (
            "A preregistered, same-day two-receiver session following the C-only TX021 pass. "
            "The threshold remains fixed; the TX021 records and all earlier sessions are prior art, not pooled rows."),
    })
    plan["design"] = {
        "question": (
            "With Board B running the same bounded TX 0.1.21 source, does each of Boards A and C, "
            "tested separately on identical RAWBURST 0.1.9 settings, obey the previously fixed q=0.16 "
            "source-off / PHY-prepared ARM-only / bounded-active rule, and do paired receiver blocks agree?"),
        "physical_session_scope": "one A/C comparison session; Board A and Board C each receive a separate 12-row disposition",
        "receiver_aliases": ["A", "C"],
        "source_alias": "B",
        "paired_blocks": 4,
        "receiver_blocks": 8,
        "rows": 24,
        "rows_per_receiver": 12,
        "rows_per_condition_per_receiver": 4,
        "active_windows": 8,
        "maximum_commanded_active_duration_ms_total": 240,
        "condition_orders_by_receiver_round": {
            str(round_id): {alias: list(order) for alias, order in orders.items()}
            for round_id, (_first, orders) in enumerate(ROUND_TEMPLATES, start=1)
        },
        "each_condition_occurs_in_each_within_block_position_at_least_once_per_receiver": True,
        "active_before_and_after_each_control_balanced_2_to_2_per_receiver": True,
        "receiver_first_order_balanced": "A first in 2 rounds and C first in 2 rounds; round order randomized",
        "prefill": "5AA",
        "sample_count": tx021.SAMPLE_COUNT,
        "channel": 1,
        "nominal_center_frequency_hz": 2_412_000_000,
        "sample_rate_hz_user_supplied": 40_000_000,
        "sample_rate_physically_calibrated": False,
        "analysis_metric": "sqrt(mean((A/512)^2 + (B/512)^2)) over each complete 2,048-word record",
        "fixed_threshold": 0.16,
        "threshold_rule_per_receiver": "all source-off and ARM-only rows <=0.16; all bounded-active rows >0.16",
        "primary_detector": "fixed q=0.16 decision independently on each receiver's 12 integrity-valid, source-control-valid rows",
        "cross_receiver_rule": "PASS requires separate PASS on A and C; a valid counterexample on either receiver is FAIL; missing/invalid rows without a valid counterexample are INCONCLUSIVE",
        "paired_q_differences": "descriptive only; do not pool receivers or fit a board adjustment",
        "stop_rule": "stop at the first failed row; no retry or replacement row",
        "source_gate_margin_after_go_us": 10_000,
        "arm_ack_to_go_max_ms": 1_000,
        "arm_lease_ms": 5_000,
        "bounded_pulse_ms": 30,
        "independent_sdk_deadline_ms": 100,
    }
    plan["randomization"] = {
        "seed_hex": seed_hex,
        "method": "seeded shuffle of four preregistered paired rounds; fixed condition orders counterbalance ACTIVE position and precedence versus each control per receiver; A/C first order is exactly two/two; fixed 5AA prefill; unique seeded 32-bit nonce per row",
        "round_order": [_round_id_for_block(schedule, block) for block in range(1, 5)],
        "receiver_first_by_pair_block": [schedule[index * 6]["receiver_alias"] for index in range(4)],
        "prefill_by_receiver_block": {alias: ["5AA"] * 4 for alias in "AC"},
    }
    plan["schedule"] = schedule
    plan["restoration"] = {
        "restore_aliases": ["A", "B", "C"],
        "install_target_aliases": ["A", "C", "B"],
        "always_attempt_installed_targets_independently_on_exit": True,
        "exact_application_image_readback_required": True,
        "fresh_final_status_A_B_C_radio_off_required": True,
        "full_flash_restore": False,
    }
    plan["interpretation_limits"] = [
        "ARM enters WIFI_STA; ARM-only is not a verified RF-off or zero-emission sham.",
        "TX clock-disable call is reported as issued; independent TX-clock readback is unavailable.",
        "Peer RAW32 response is a relative code-domain observation, not calibrated RF output.",
        "The nominal sample rate is user-supplied and uncalibrated.",
        "Condition-level threshold decisions are reported separately for Boards A and C; no receiver pooling or board-specific threshold fitting is allowed.",
        "The prior A/C 0.1.7 active-only batch and 0.1.9 phase-slope campaign do not validate this fixed q=0.16 endpoint.",
        "The four-round schedule balances the primary threshold controls but is not a full six-permutation or equal directed-transition study; it does not assess general carryover effects.",
        "The preceding TX021 Board C run is prior evidence and is not included as a row in this run.",
        "No claim of absolute frequency, power, spectrum, ambient-RF absence or compliance is supported.",
    ]
    if observation is not None:
        archived_baseline = tx021._read_json(
            tx021._repo_file(tx021.IDENTITY_BASELINE.as_posix(), root))
        archived_identities = {
            "A": archived_baseline["receivers"]["A"]["usb_identity_sha256"],
            "B": archived_baseline["source_profile"]["usb_identity_sha256"],
            "C": archived_baseline["receivers"]["C"]["usb_identity_sha256"],
        }
        identity_policy = _geometry_identity_reassignment_policy(
            plan["device_scope"]["usb_identity_sha256_by_alias"], archived_identities)
        if identity_policy == "archived-endpoint-map-unchanged":
            plan["identity_baseline"].pop("reassignment_override", None)
        else:
            plan["identity_baseline"]["reassignment_override"] = identity_policy
        plan["outputs"] = {
            "root": run_root.as_posix(),
            "preregistration": (run_root / "preregistration.json").as_posix(),
            "installation": (run_root / "installation.json").as_posix(),
            "run_order": (run_root / "run-order.json").as_posix(),
            "analysis": (run_root / "analysis.json").as_posix(),
            "verification": (run_root / "independent-verification.json").as_posix(),
            "restoration": (run_root / "restoration.json").as_posix(),
        }
        plan["geometry_transfer"] = {
            "question": (
                "Does the previously frozen TX022 per-receiver q=0.16 source-state rule "
                "reproduce in the operator-confirmed L/M/R ceiling-line layout?"),
            "station_observation_file": observation["file"],
            "station_observation_sha256": observation["sha256"],
            "station_observation_schema": observation["schema"],
            "station_observation_status": observation["status"],
            "layout": observation["layout"],
            "identity_assignment": observation["identity_assignment"],
            "archived_usb_endpoint_hashes": archived_identities,
            "identity_reassignment_policy": identity_policy,
            "current_preflight_usb_endpoint_hashes": dict(
                plan["device_scope"]["usb_identity_sha256_by_alias"]),
            "cable_handling": observation["cable_handling"],
            "scientific_scope": (
                "Transfer of the existing sample-domain source-state association to this recorded setup; "
                "not a test that spacing, the rail, or any cable caused the response, and not a "
                "radiated-only mechanism test."),
            "execution_source_sha256": {
                relative: tx021._source_sha256(tx021._repo_file(relative, root))
                for relative in (
                    "tools/preregister_tx022_matched_receivers.py",
                    "tools/run_tx022_matched_receivers.py",
                    "tools/verify_tx022_matched_receivers.py",
                    "tools/verify_tx022_matched_receivers_postrun.py",
                )
            },
        }
        plan["design"]["question"] = plan["geometry_transfer"]["question"]
        plan["interpretation_limits"].append(
            "The station layout is operator-confirmed and hash-bound; unmeasured cable details remain unknown, are held as found, and cannot be assigned causality by q.")
    return plan


def validate_plan(plan_path: Path, plan: dict[str, Any], *, repo_root: Path = ROOT) -> None:
    root = Path(repo_root).resolve()
    path = Path(plan_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("preregistration must be inside this repository") from exc
    if not path.is_file() or tx021._read_json(path) != plan:
        raise ValueError("in-memory plan differs from the frozen plan file")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("expected a frozen NOT-RUN TX022 preregistration")
    created = datetime.fromisoformat(str(plan["created_utc"]).replace("Z", "+00:00"))
    preflight_file = tx021._repo_file(plan["preflight_collection"]["file"], root)
    geometry = plan.get("geometry_transfer")
    station_observation_path = (
        tx021._repo_file(geometry["station_observation_file"], root) if geometry is not None
        else None)
    rebuilt = build_plan(preflight_file.parent,
                         seed_hex=plan["randomization"]["seed_hex"],
                         now_utc=created, repo_root=root,
                         station_observation_path=station_observation_path)
    if rebuilt != plan:
        raise ValueError("plan differs from its pinned preflight, artifacts, schedule or source closure")
    if path != tx021._repo_file(plan["outputs"]["preregistration"], root):
        raise ValueError("preregistration path differs from the unique output path in the plan")
    identities = plan["device_scope"]["usb_identity_sha256_by_alias"]
    expected = expected_schedule(plan["randomization"]["seed_hex"], identities)
    validate_schedule(expected)
    if plan["schedule"] != expected:
        raise ValueError("schedule differs from the seeded four-round balanced design")
    if (len(plan["schedule"]) != 24 or
            plan["design"].get("active_windows") != 8 or
            plan["installation_order"] != ["A", "C", "B"] or
            plan["restoration"].get("restore_aliases") != list("ABC")):
        raise ValueError("plan has an unsupported row count, active-window cap, or recovery scope")


def write_plan(plan: dict[str, Any], *, repo_root: Path = ROOT) -> Path:
    root = Path(repo_root).resolve()
    output = root / plan["outputs"]["preregistration"]
    try:
        output.resolve().relative_to(root)
    except ValueError as exc:
        raise ValueError("plan output must remain inside this repository") from exc
    if output.exists():
        raise FileExistsError(f"refusing to overwrite frozen plan: {output}")
    output.parent.mkdir(parents=True, exist_ok=False)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8", newline="\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True)
    parser.add_argument("--seed", type=str.upper,
                        help="optional 64-bit uppercase hexadecimal randomization seed")
    parser.add_argument(
        "--station-observation", type=Path,
        help="bind a frozen operator-confirmed geometry/cable observation for a new transfer run")
    args = parser.parse_args()
    seed = args.seed or secrets.token_hex(SEED_LENGTH // 2).upper()
    try:
        plan = build_plan(args.preflight_dir, seed_hex=seed,
                          station_observation_path=args.station_observation)
        output = write_plan(plan)
        validate_plan(output, plan)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS", "schema": SCHEMA, "seed_hex": seed,
        "receiver_first_by_pair_block": plan["randomization"]["receiver_first_by_pair_block"],
        "round_order": plan["randomization"]["round_order"],
        "capture_count": len(plan["schedule"]),
        "rows_per_receiver": plan["design"]["rows_per_receiver"],
        "bounded_active_events": plan["design"]["active_windows"],
        "geometry_transfer": "geometry_transfer" in plan,
        "preregistration": output.relative_to(ROOT).as_posix(),
        "sha256": tx021._sha256(output),
        "physical_activity": False,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
