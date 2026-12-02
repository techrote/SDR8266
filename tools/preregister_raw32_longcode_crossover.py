#!/usr/bin/env python3
"""Freeze a BANK32 A/C receiver-station crossover plan.

Freezing requires a fresh identity/off preflight and operator-recorded Board B
source setup plus P1/P2 receiver-station geometry. The resulting plan is
one-shot and does not itself install firmware, capture data, or authorize TX
without the runner's separate operator confirmation.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    ACTIVE_DURATION_MS,
    ACTIVE_EVENT_COUNT,
    BLOCK_COUNT,
    CAPTURE_COUNT,
    COMMAND_DURATION_CAP_MS,
    CONDITIONS,
    POSITION_SCHEMA,
    RECEIVERS,
    SCIENTIFIC_HYPOTHESES,
    SCIENTIFIC_QUESTION,
    STATION_BUNDLE_SCOPE,
    assignment_for_block,
    crossover_contract,
    expected_schedule,
    validate_position_geometry,
    validate_schedule,
)
import preregister_raw32_longcode_pilot as pilot_plan  # noqa: E402
from preregister_raw32_q_transfer import _validate_preflight  # noqa: E402

PLAN_SCHEMA = "sdr8266-raw32-longcode-crossover-plan/4"
MISSION = "SDR8266-RX-LONGCODE-CROSSOVER-001"
MAX_PREFLIGHT_AGE_S = 30 * 60
POSITION_CONFIRMATION_PATTERN = "block-{block:02d}-position.json"
OFF_PROBE_PATTERN = "block-{block:02d}-off-{phase}.json"

# Bind the complete existing pilot dependency closure and every crossover
# implementation file. This plan intentionally has a distinct closure/schema;
# it does not validate or replace any frozen 24-bank pilot.
IMPLEMENTATION_FILES = tuple(dict.fromkeys((
    *pilot_plan.IMPLEMENTATION_FILES,
    "python/sdr8266/raw32_longcode_crossover.py",
    "python/sdr8266/build_provenance.py",
    "python/sdr8266/duplex_clock_alignment.py",
    "python/sdr8266/raw32_pulse_envelope.py",
    "python/sdr8266/raw32_pulse_envelope_analysis.py",
    "python/sdr8266/raw32_q_transfer.py",
    "python/sdr8266/rawburst_bank.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/tx021_reference.py",
    "python/sdr8266/tx_burst_timing.py",
    "tools/preview_raw32_longcode_crossover.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/preregister_raw32_pulse_envelope.py",
    "tools/run_raw32_bank_smoke.py",
    "tools/run_raw32_pulse_envelope.py",
    "tools/analyze_raw32_longcode_endpoint_occupancy.py",
    "tools/preregister_raw32_longcode_crossover.py",
    "tools/run_raw32_longcode_crossover.py",
    "tools/analyze_raw32_longcode_crossover.py",
    "tools/verify_raw32_longcode_crossover.py",
    "tests/test_raw32_longcode_crossover.py",
    "tests/test_raw32_longcode_crossover_plan.py",
    "tests/test_raw32_longcode_crossover_runner.py",
    "tests/test_raw32_longcode_crossover_analysis.py",
    "tests/test_analyze_raw32_longcode_endpoint_occupancy.py",
)))
ARTIFACT_KEYS = {"receiver_target", "source_target", "restore_A", "restore_B", "restore_C"}
# Recovery executes these current helpers after an interrupted flash attempt.
# Their exact hashes must still match the plan even though unrelated campaign
# scorer/runner sources are deliberately not a barrier to restoration.
RECOVERY_IMPLEMENTATION_FILES = frozenset({
    "python/sdr8266/build_provenance.py",
    "python/sdr8266/duplex_clock_alignment.py",
    "python/sdr8266/pilot.py",
    "python/sdr8266/raw32_longcode_bank.py",
    "python/sdr8266/raw32_longcode_crossover.py",
    "python/sdr8266/raw32_pulse_envelope.py",
    "python/sdr8266/raw32_pulse_envelope_analysis.py",
    "python/sdr8266/raw32_q_transfer.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst_bank.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst_longcode_bank.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/tx021_reference.py",
    "python/sdr8266/tx_burst_timing.py",
    "tools/freeze_raw32_longcode_bank_smoke.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/preregister_raw32_longcode_crossover.py",
    "tools/preregister_raw32_longcode_pilot.py",
    "tools/preregister_raw32_q_transfer.py",
    "tools/preregister_raw32_pulse_envelope.py",
    "tools/run_raw32_bank_smoke.py",
    "tools/run_raw32_longcode_bank_smoke.py",
    "tools/run_raw32_longcode_crossover.py",
    "tools/run_raw32_longcode_pilot.py",
    "tools/run_raw32_pulse_envelope.py",
})


def _repo_path(value: str | Path, label: str) -> Path:
    candidate = Path(value)
    resolved = candidate.resolve() if candidate.is_absolute() else (ROOT / candidate).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must remain inside the SDR8266 repository") from exc
    return resolved


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return _sha256(text.encode("utf-8"))


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _write_frozen(path: Path, plan: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(_json_bytes(plan))
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    path.chmod(0o444)


def _expected_outputs(plan_path: Path) -> dict[str, Any]:
    directory = plan_path.parent
    return {
        "root": _relative(directory),
        "preregistration": _relative(plan_path),
        "installation": _relative(directory / "installation.json"),
        "run": _relative(directory / "run.json"),
        "analysis": _relative(directory / "analysis.json"),
        "restoration": _relative(directory / "restoration.json"),
        "restoration_helper": _relative(directory / "restoration-helper.json"),
        "restoration_recovery": _relative(directory / "restoration-recovery.json"),
        "preinstall_radio_off": _relative(directory / "preinstall-radio-off.json"),
        "position_confirmations": {
            str(block): _relative(directory / POSITION_CONFIRMATION_PATTERN.format(block=block))
            for block in range(1, BLOCK_COUNT + 1)
        },
        "off_probe_receipts": {
            f"{block}:{phase}": _relative(
                directory / OFF_PROBE_PATTERN.format(block=block, phase=phase))
            for block in range(1, BLOCK_COUNT + 1)
            for phase in ("before", "after")
        },
    }


def _position_geometry_hash(geometry: dict[str, Any]) -> str:
    return _sha256(json.dumps(geometry, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode("utf-8"))


def _check_artifacts(plan: dict[str, Any], *, recovery: bool = False) -> None:
    artifacts = plan.get("artifacts")
    if not isinstance(artifacts, dict) or set(artifacts) != ARTIFACT_KEYS:
        raise ValueError("plan must bind exact BANK32, TX, and A/B/C restore artifacts")
    if recovery:
        # Recovery is deliberately independent of current target/source builds:
        # it needs only the exact original applications and their build receipts.
        selected = {name: artifacts[name] for name in ("restore_A", "restore_B", "restore_C")}
    else:
        current = pilot_plan._artifacts()
        if current != artifacts:
            raise ValueError("current target or exact A/B/C restoration artifacts differ from plan")
        selected = artifacts
    for name, artifact in selected.items():
        if not isinstance(artifact, dict):
            raise ValueError(f"{name} artifact record must be an object")
        image = _repo_path(artifact["image_file"], f"{name} image")
        receipt = _repo_path(artifact["receipt_file"], f"{name} build receipt")
        if (not image.is_file() or image.stat().st_size != artifact.get("image_bytes") or
                _sha256(image.read_bytes()) != artifact.get("image_sha256") or
                not receipt.is_file() or _sha256(receipt.read_bytes()) != artifact.get("receipt_sha256")):
            raise ValueError(f"{name} image or build receipt changed after plan freeze")


def _validate_recovery_helper_hashes(plan: dict[str, Any]) -> None:
    implementation = plan.get("implementation_file_sha256_normalized_lf")
    if not isinstance(implementation, dict):
        raise ValueError("recovery plan has no frozen implementation source hashes")
    missing = RECOVERY_IMPLEMENTATION_FILES - set(implementation)
    if missing:
        raise ValueError("frozen plan omits recovery helper hashes: " +
                         ", ".join(sorted(missing)))
    frozen_head = plan.get("repository_head_at_freeze", "unknown")
    for relative in sorted(RECOVERY_IMPLEMENTATION_FILES):
        expected = implementation.get(relative)
        if (not isinstance(expected, str) or len(expected) != 64 or
                any(char not in "0123456789ABCDEF" for char in expected)):
            raise ValueError(f"frozen recovery helper digest is malformed: {relative}")
        path = _repo_path(relative, "frozen recovery helper")
        if not path.is_file() or _source_sha256(path) != expected:
            raise ValueError(
                f"recovery helper changed: {relative}; refusing to execute changed restore code. "
                f"Use a detached checkout at repository_head_at_freeze {frozen_head}, copy the exact "
                "campaign evidence directory and plan-bound restore image/build-receipt files to "
                "their same relative paths, then run "
                "`python tools/run_raw32_longcode_crossover.py --restore-only --plan "
                "<campaign>/preregistration.json --installation-checkpoint "
                "<campaign>/installation.json` from that checkout.")


def validate_plan_data(plan: dict[str, Any], plan_path: Path, *, live: bool = False,
                       now_utc: datetime | None = None,
                       recovery: bool = False) -> dict[str, Any]:
    """Validate the crossover schema and its complete source/preflight closure."""
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("runner requires an immutable NOT-RUN crossover plan")
    if recovery:
        _validate_recovery_helper_hashes(plan)
    seed_text = plan.get("schedule_seed")
    if (not isinstance(seed_text, str) or len(seed_text) != 16 or
            any(char not in "0123456789ABCDEF" for char in seed_text)):
        raise ValueError("schedule seed must contain 16 uppercase hexadecimal digits")
    seed = int(seed_text, 16)
    schedule = expected_schedule(seed)
    validate_schedule(schedule, seed)
    if plan.get("schedule") != schedule:
        raise ValueError("plan schedule differs from the deterministic crossover seed")
    geometry = validate_position_geometry(plan.get("position_geometry"))
    if (geometry != plan.get("position_geometry") or
            plan.get("position_geometry_sha256") != _position_geometry_hash(geometry)):
        raise ValueError("frozen source/station geometry or its digest is invalid")
    if plan.get("source_setup_sha256") != _position_geometry_hash(geometry["source"]):
        raise ValueError("frozen Board B source setup or its digest is invalid")
    if plan.get("position_effect_scope") != STATION_BUNDLE_SCOPE:
        raise ValueError("frozen position effect must remain a station-bundle effect")
    if (plan.get("scientific_question") != SCIENTIFIC_QUESTION or
            plan.get("hypotheses") != SCIENTIFIC_HYPOTHESES):
        raise ValueError("frozen question and hypotheses must distinguish receiver identity from station bundle")
    if plan.get("source_location") != {
            "board_alias": "B",
            "movement": "fixed for every block and capture",
            "reference_origin": geometry["coordinate_datum"]["source_point"],
        }:
        raise ValueError("source location does not match the exact frozen coordinate datum")
    if plan.get("position_confirmation") != {
            "per_block_operator_confirmation_required": True,
            "confirmation_schema": POSITION_SCHEMA,
            "exact_token_template": "CONFIRM-BLOCK-{block:02d}-A@{P1|P2}-C@{P1|P2}-RADIOS-OFF",
            "identity_bound_all_board_off_receipts_before_and_after": True,
            "position_receipt_persisted_before_first_block_capture": True,
    }:
        raise ValueError("position confirmation schema differs from the versioned plan contract")
    contract = crossover_contract()
    if plan.get("experiment_contract") != contract:
        raise ValueError("crossover analysis/resource contract changed")
    replication = plan.get("replication", {})
    if (not isinstance(replication, dict) or
            replication.get("assignment_randomization") != contract["assignment_randomization"]):
        raise ValueError("replication assignment randomization differs from the frozen contract")
    if (plan.get("mission") != MISSION or
            plan.get("resource_limits") != {
                "max_bounded_active_events": ACTIVE_EVENT_COUNT,
                "commanded_duration_per_event_ms": ACTIVE_DURATION_MS,
                "maximum_commanded_duration_ms": COMMAND_DURATION_CAP_MS,
                "firmware_hard_stop_ms": 3300,
            } or
            len(schedule) != CAPTURE_COUNT or
            sum(row["condition"] == "bounded-active" for row in schedule) != ACTIVE_EVENT_COUNT):
        raise ValueError("mission resource limits differ from the frozen crossover contract")

    identities = plan.get("usb_identity_sha256_by_alias")
    boards = plan.get("boards")
    ports = plan.get("ports")
    if (not isinstance(identities, dict) or set(identities) != set("ABC") or
            len(set(identities.values())) != 3 or
            not isinstance(boards, dict) or set(boards) != set("ABC") or
            not isinstance(ports, dict) or set(ports) != set("ABC") or
            any(not isinstance(identities[a], str) or len(identities[a]) != 64 or
                boards[a].get("usb_identity_sha256") != identities[a] or
                boards[a].get("port_at_preflight") != ports[a] for a in "ABC")):
        raise ValueError("frozen A/B/C identity and transient-port map is inconsistent")

    preflight_ref = plan.get("preflight", {})
    collection_ref = preflight_ref.get("collection", {})
    collection_path = _repo_path(collection_ref.get("file", ""), "frozen preflight collection")
    if (not collection_path.is_file() or
            _sha256(collection_path.read_bytes()) != collection_ref.get("sha256")):
        raise ValueError("frozen A/B/C identity/off preflight is missing or changed")
    if live:
        current_time = datetime.now(timezone.utc) if now_utc is None else now_utc
    else:
        created = datetime.fromisoformat(plan["created_utc"].replace("Z", "+00:00"))
        if created.tzinfo is None or created.utcoffset() is None:
            raise ValueError("plan created_utc must be timezone-aware")
        current_time = created.astimezone(timezone.utc)
    preflight, bindings = _validate_preflight(collection_path, now_utc=current_time)
    if (preflight.get("boards") != boards or
            bindings.get("collection") != collection_ref or
            bindings.get("boards") != preflight_ref.get("board_receipts")):
        raise ValueError("frozen A/B/C profile and preflight receipts do not match the plan")
    if live:
        created = datetime.fromisoformat(preflight["created_utc"].replace("Z", "+00:00"))
        age_s = (current_time - created).total_seconds()
        if age_s < -5 or age_s > min(MAX_PREFLIGHT_AGE_S,
                                     int(preflight_ref.get("max_age_seconds_at_run", -1))):
            raise ValueError("fresh identity/off preflight is future-dated or stale")

    implementation = plan.get("implementation_file_sha256_normalized_lf")
    if not isinstance(implementation, dict) or not implementation:
        raise ValueError("crossover plan has no frozen implementation source closure")
    if not recovery and set(implementation) != set(IMPLEMENTATION_FILES):
        raise ValueError("crossover source closure differs from the current implementation")
    for relative, expected in implementation.items():
        path = _repo_path(relative, "crossover implementation source")
        if (not isinstance(expected, str) or len(expected) != 64 or
                any(char not in "0123456789ABCDEF" for char in expected)):
            raise ValueError(f"frozen implementation digest is malformed: {relative}")
        if not recovery and (not path.is_file() or _source_sha256(path) != expected):
            raise ValueError(f"frozen crossover implementation changed: {relative}")
    _check_artifacts(plan, recovery=recovery)
    if plan.get("source_profile") != pilot_plan._LONG_CODE_TX_PROFILE_021:
        raise ValueError("frozen source profile differs from TX 0.1.21 bounded long-code profile")
    if plan.get("analysis") != {
            "metric": "absolute Pearson correlation of signed-10 q rows 0..30 against the fixed code",
            "threshold": 0.80,
            "alignment_search": False,
            "polarity_search": "absolute value only",
            "guard_row_31_included": False,
            "same_detector_applied_to": list(CONDITIONS),
            "receiver_position_outcomes": "four separate A/C-by-P1/P2 station-bundle cells; no pooling",
            "position_effect_scope": STATION_BUNDLE_SCOPE,
            "cell_pass_rule": contract["score"]["cell_pass_rule"],
            "endpoint_occupancy": "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE; cannot change the fixed score gate",
    }:
        raise ValueError("fixed score definition differs from the preregistered 0.80 detector")
    if plan.get("outputs") != _expected_outputs(plan_path):
        raise ValueError("frozen crossover output paths differ from the plan directory")
    if plan_path.read_bytes() != _json_bytes(plan):
        raise ValueError("frozen plan is not canonical JSON")
    return plan


def freeze(output_path: Path, preflight_collection_path: Path,
           position_geometry: dict[str, Any], seed: int | None = None, *,
           now_utc: datetime | None = None) -> dict[str, Any]:
    """Freeze one immutable plan; no hardware is opened by this function."""
    output_path = _repo_path(output_path, "crossover plan output")
    preflight_path = _repo_path(preflight_collection_path, "fresh preflight collection")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite crossover plan: {output_path}")
    if output_path.parent.exists() and any(output_path.parent.iterdir()):
        raise ValueError("crossover plan directory must be empty; keep preflight elsewhere")
    now = datetime.now(timezone.utc) if now_utc is None else now_utc
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("freeze time must be timezone-aware")
    now = now.astimezone(timezone.utc)
    selected_seed = secrets.randbits(64) if seed is None else seed
    if not isinstance(selected_seed, int) or isinstance(selected_seed, bool) or not 0 <= selected_seed < 2**64:
        raise ValueError("seed must be an unsigned 64-bit integer")

    geometry = validate_position_geometry(position_geometry)
    preflight, bindings = _validate_preflight(preflight_path, now_utc=now)
    artifacts = pilot_plan._artifacts()
    source_hashes: dict[str, str] = {}
    for relative in IMPLEMENTATION_FILES:
        path = _repo_path(relative, f"implementation source {relative}")
        if not path.is_file():
            raise ValueError(f"required crossover source file is missing: {relative}")
        source_hashes[relative] = _source_sha256(path)
    schedule = expected_schedule(selected_seed)
    validate_schedule(schedule, selected_seed)
    seed_text = f"{selected_seed:016X}"
    repo_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                               capture_output=True, text=True).stdout.strip()
    assignments = [assignment_for_block(schedule, block) for block in range(1, BLOCK_COUNT + 1)]
    outputs = _expected_outputs(output_path)
    contract = crossover_contract()
    plan = {
        "schema": PLAN_SCHEMA,
        "mission": MISSION,
        "claim_class": "PHYSICAL-EXPERIMENT-PLAN",
        "result": "NOT-RUN",
        "created_utc": now.isoformat(),
        "repository_head_at_freeze": repo_head,
        "immutability": {
            "exclusive_create": True,
            "filesystem_read_only_after_freeze": True,
            "any_content_change_invalidates_plan": True,
            "run_once": True,
            "interrupted_capture_campaign_must_not_resume": True,
        },
        "scientific_question": SCIENTIFIC_QUESTION,
        "hypotheses": dict(SCIENTIFIC_HYPOTHESES),
        "preflight": {
            "created_utc": preflight["created_utc"],
            "max_age_seconds_at_run": MAX_PREFLIGHT_AGE_S,
            "collection": bindings["collection"],
            "board_receipts": bindings["boards"],
            "all_boards_radio_off": True,
        },
        "boards": preflight["boards"],
        "ports": {alias: preflight["boards"][alias]["port_at_preflight"] for alias in "ABC"},
        "usb_identity_sha256_by_alias": {
            alias: preflight["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "source_location": {
            "board_alias": "B",
            "movement": "fixed for every block and capture",
            "reference_origin": geometry["coordinate_datum"]["source_point"],
        },
        "position_geometry": geometry,
        "position_geometry_sha256": _position_geometry_hash(geometry),
        "source_setup_sha256": _position_geometry_hash(geometry["source"]),
        "position_effect_scope": STATION_BUNDLE_SCOPE,
        "position_confirmation": {
            "per_block_operator_confirmation_required": True,
            "confirmation_schema": POSITION_SCHEMA,
            "exact_token_template": "CONFIRM-BLOCK-{block:02d}-A@{P1|P2}-C@{P1|P2}-RADIOS-OFF",
            "identity_bound_all_board_off_receipts_before_and_after": True,
            "position_receipt_persisted_before_first_block_capture": True,
        },
        "artifacts": artifacts,
        "implementation_file_sha256_normalized_lf": source_hashes,
        "schedule_seed": seed_text,
        "schedule": schedule,
        "block_assignments": assignments,
        "replication": {
            "blocks": BLOCK_COUNT,
            "assignment_randomization": contract["assignment_randomization"],
            "captures": CAPTURE_COUNT,
            "receivers": list(RECEIVERS),
            "positions": ["P1", "P2"],
            "conditions": list(CONDITIONS),
            "banks_per_receiver_position_condition_cell": 4,
            "operator_move_only_between_blocks": True,
            "replacement_or_retry": "none; first failed gate stops the campaign",
        },
        "receiver_profile": {
            "firmware": "sdr8266-rawburst",
            "version": "BANK32-0.1.2",
            "cpu_mhz": 80,
            "baud": 115200,
            "channel": 1,
            "center_mhz": 2412,
            "rx_pll_offset_units": 0,
            "rows": 32,
            "samples_per_row": 64,
            "rows_0_30_role": "fixed chips 0..30",
            "row_31_role": "guard only; excluded from score",
            "first_row_us": 1000,
            "row_period_us": 100000,
            "maximum_row_lateness_us": 1000,
        },
        "source_profile": pilot_plan._LONG_CODE_TX_PROFILE_021,
        "source_protocol": {
            "source-off": "status before and after only; no ARM, START, or ESTOP command",
            "arm-only": "ARM LOW_POWER_ISM_2412 before BANK GO; no START; ESTOP and verify stopped/off",
            "bounded-active": "ARM; TX START LONG_CODE_PILOT after BANKREADY; require exact ACK/natural DONE/OFF",
            "ack_to_go_ms": [10, 50],
            "start_write_to_go_max_ms": 90,
            "go_write_to_bankstart_max_ms": 15,
            "timing_scope": "host monotonic serial-path brackets plus receiver CPU-local row schedule; no shared RF/sample clock",
        },
        "analysis": {
            "metric": "absolute Pearson correlation of signed-10 q rows 0..30 against the fixed code",
            "threshold": 0.80,
            "alignment_search": False,
            "polarity_search": "absolute value only",
            "guard_row_31_included": False,
            "same_detector_applied_to": list(CONDITIONS),
            "receiver_position_outcomes": "four separate A/C-by-P1/P2 station-bundle cells; no pooling",
            "position_effect_scope": STATION_BUNDLE_SCOPE,
            "cell_pass_rule": contract["score"]["cell_pass_rule"],
            "endpoint_occupancy": "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE; cannot change the fixed score gate",
        },
        "experiment_contract": contract,
        "resource_limits": {
            "max_bounded_active_events": ACTIVE_EVENT_COUNT,
            "commanded_duration_per_event_ms": ACTIVE_DURATION_MS,
            "maximum_commanded_duration_ms": COMMAND_DURATION_CAP_MS,
            "firmware_hard_stop_ms": 3300,
        },
        "independent_gates": {
            "acquisition_integrity": "count/CRC/SHA/guard/overrun/lease/row schedule/receiver safe-off per bank",
            "source_event": "exact profile, ARM/START/ACK/DONE, controls, source-off and host timing",
            "scientific_score": "fixed 0.80 zero-lag correlation rule, all four receiver-station bundle cells separately",
            "position_confirmation": "fresh identity-bound all-board off probes before and after every block assignment",
            "restoration": "exact A/B/C restore image write/readback plus final all-board radio-off verification",
            "interpretation": contract["interpretation"],
        },
        "stop_criteria": [
            "any identity/port/preflight/profile ambiguity or changed artifact/source closure",
            "any move without all-board identity-bound radio-off immediately before and after confirmation",
            "any placement token not matching the next exact block assignment",
            "any capture/source/profile/timing/ACK/DONE/source-off gate failure",
            "any active START attempt exceeding 16 events or 49.6 s commanded-duration cap",
            "no retry, replacement bank, alignment search, threshold change, or cell pooling",
            "any interruption forbids resume; only plan-bound restore-only recovery is allowed",
        ],
        "restoration_policy": {
            "restore_all_boards": ["A", "B", "C"],
            "restore_after_any_target_flash_attempt": True,
            "restore_on_pass_failure_or_interrupt": True,
            "exact_app_image_readback_required": True,
            "final_radio_off_required": True,
            "recovery_order": "identity-check A/B/C; force source-off; receiver OFF; flash exact B/A/C restore images; verify readback/final all-board radio-off",
        },
        "scope": {
            "hardware": "three positively identified ESP8266 boards only",
            "source_alias": "B",
            "receiver_aliases": list(RECEIVERS),
            "other_endpoints_opened": [],
            "transmit_band": "2.4 GHz ISM channel 1 / 2412 MHz only",
            "custom_tx_default": "disabled; runner requires two explicit operator gates",
            "ambient_rf_measurement": False,
        },
        "outputs": outputs,
    }
    _write_frozen(output_path, plan)
    return plan


def validate_frozen_plan(plan_path: Path, *, live: bool = False,
                         now_utc: datetime | None = None) -> tuple[dict[str, Any], str]:
    plan_path = _repo_path(plan_path, "crossover preregistration")
    plan = _read_json(plan_path, "crossover preregistration")
    validate_plan_data(plan, plan_path, live=live, now_utc=now_utc)
    return plan, _sha256(plan_path.read_bytes())


def validate_recovery_plan(plan_path: Path) -> tuple[dict[str, Any], str]:
    """Validate only immutable plan structure and exact restore artifacts.

    Recovery must remain possible after implementation files change. The
    frozen plan and installation checkpoint still bind by exact bytes/hash,
    while original A/B/C restore images and build receipts are rechecked.
    """
    plan_path = _repo_path(plan_path, "crossover recovery preregistration")
    plan = _read_json(plan_path, "crossover recovery preregistration")
    validate_plan_data(plan, plan_path, live=False, recovery=True)
    return plan, _sha256(plan_path.read_bytes())


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-collection", type=Path, required=True)
    parser.add_argument("--positions-json", type=Path, required=True,
                        help=("versioned Board B source setup plus P1/P2 station geometry, "
                              "measurement methods, cable routes, and placement context"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=lambda value: int(value, 0),
                        help="unsigned 64-bit schedule seed (decimal or 0x-prefixed)")
    args = parser.parse_args()
    try:
        geometry_data = json.loads(args.positions_json.read_text(encoding="utf-8"))
        plan = freeze(args.output, args.preflight_collection, geometry_data, args.seed)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": plan["result"],
        "plan_file": plan["outputs"]["preregistration"],
        "schedule_seed": plan["schedule_seed"],
        "capture_count": len(plan["schedule"]),
        "active_event_count": sum(row["condition"] == "bounded-active" for row in plan["schedule"]),
        "max_commanded_duration_ms": plan["resource_limits"]["maximum_commanded_duration_ms"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
