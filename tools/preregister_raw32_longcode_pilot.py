#!/usr/bin/env python3
"""Freeze the balanced 24-bank Board A/C long-code pilot experiment."""

from __future__ import annotations

import hashlib
import json
import os
import random
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_bank import (  # noqa: E402
    _LONG_CODE_TX_PROFILE_021,
    CODE_BITS,
    CORRELATION_THRESHOLD,
)
from preregister_raw32_q_transfer import _validate_preflight  # noqa: E402
from freeze_raw32_longcode_bank_smoke import (  # noqa: E402
    _validate_artifacts as _validate_bank_artifacts,
)

PLAN_SCHEMA = "sdr8266-raw32-longcode-pilot-preregistration/1"
RUN_SCHEMA = "sdr8266-raw32-longcode-pilot-run/1"
MISSION = "SDR8266-RX-LONGCODE-PILOT-001"
RECEIVERS = ("A", "C")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
BLOCKS = 4
CAPTURE_COUNT = BLOCKS * len(RECEIVERS) * len(CONDITIONS)
MAX_ACTIVE_EVENTS = 8
ACTIVE_DURATION_MS = 3_100
COMMAND_GATE_ON_CAP_MS = 24_800
MAX_PREFLIGHT_AGE_S = 30 * 60

# This closure binds the host runner, fixed scorer, serial paths, firmware
# sources/build tooling, and focused tests. Plans must be regenerated after any
# source change; there is no version-bump escape hatch.
IMPLEMENTATION_FILES = (
    "python/sdr8266/raw32_longcode_bank.py",
    "python/sdr8266/rawburst_longcode_bank.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst018.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/pilot.py",
    "specimens/tx/platformio.ini",
    "specimens/tx/src/main.cpp",
    "specimens/rawburst019longcodebankruntime/platformio.ini",
    "specimens/rawburst019longcodebankruntime/src/main.cpp",
    "tools/build_rawburst_longcode_bank.py",
    "tools/prepare_raw32_preflight.py",
    "tools/preregister_raw32_q_transfer.py",
    "tools/freeze_raw32_longcode_bank_smoke.py",
    "tools/run_raw32_longcode_bank_smoke.py",
    "tests/test_raw32_longcode_bank_smoke.py",
    "tools/analyze_raw32_longcode_bank.py",
    "tools/run_raw32_pulse_envelope.py",
    "tools/run_raw32_bank_smoke.py",
    "tools/preregister_raw32_longcode_pilot.py",
    "tools/run_raw32_longcode_pilot.py",
    "tools/analyze_raw32_longcode_pilot_campaign.py",
    "tools/verify_raw32_longcode_pilot_reference.py",
    "tests/test_raw32_longcode_pilot.py",
    "tests/test_raw32_longcode_bank.py",
    "tests/test_raw32_longcode_pilot_reference.py",
)

ARTIFACT_SPECS = {
    "restore_A": (
        "evidence/build/rx-rawburst-0.1.3.json",
        "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "rx-rawburst-0.1.3",
    ),
    "source_target": (
        "evidence/build/tx-fixed-2412-armreadback-0.1.21.json",
        "dist/tx-armreadback-0.1.21/sdr8266-tx-fixed-2412-armreadback-0.1.21.bin",
        "tx-fixed-2412-armreadback-0.1.21",
    ),
}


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


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest().upper()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def expected_schedule(seed: int) -> list[dict[str, Any]]:
    """Generate four randomized, receiver-paired blocks without replacement."""
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**64:
        raise ValueError("schedule seed must be an unsigned 64-bit integer")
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
    validate_schedule(schedule, seed)
    return schedule


def validate_schedule(schedule: Any, seed: int) -> None:
    expected = expected_schedule_unchecked(seed)
    if schedule != expected:
        raise ValueError("schedule differs from the deterministic seeded randomized blocks")
    if len(schedule) != CAPTURE_COUNT:
        raise ValueError("the frozen schedule must contain exactly 24 banks")
    for receiver in RECEIVERS:
        for condition in CONDITIONS:
            count = sum(row["receiver_alias"] == receiver and row["condition"] == condition
                        for row in schedule)
            if count != 4:
                raise ValueError("each receiver/condition cell must contain exactly four banks")
    for block in range(1, BLOCKS + 1):
        rows = [row for row in schedule if row["block"] == block]
        if (len(rows) != 6 or
                {(row["receiver_alias"], row["condition"]) for row in rows} !=
                {(receiver, condition) for receiver in RECEIVERS for condition in CONDITIONS}):
            raise ValueError("each randomized block must contain all six receiver/condition cells")


def expected_schedule_unchecked(seed: int) -> list[dict[str, Any]]:
    """Internal generator used by validation to avoid recursive validation."""
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**64:
        raise ValueError("schedule seed must be an unsigned 64-bit integer")
    rng = random.Random(seed)
    result: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCKS + 1):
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
                    "receiver_alias": receiver,
                    "condition": condition,
                    "capture_id": f"LC{sequence:02d}",
                    "row_mapping": "row 0..30 to code chip 0..30; row 31 guard",
                })
    return result


def _build_entry(receipt_relative: str, image_relative: str,
                 expected_specimen: str) -> dict[str, Any]:
    receipt_path = _repo_path(receipt_relative, f"{expected_specimen} build receipt")
    receipt = _read_json(receipt_path, f"{expected_specimen} build receipt")
    if (receipt.get("result") != "PASS" or
            receipt.get("claim_class") != "TARGET-BUILD" or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("specimen") != expected_specimen):
        raise ValueError(f"{expected_specimen} is not a validated target build")
    image_path = _repo_path(image_relative, f"{expected_specimen} image")
    expected_hash = str(receipt.get("artifact_sha256") or receipt.get("sha256", "")).upper()
    expected_bytes = receipt.get("artifact_bytes") or receipt.get("bytes")
    declared_path = receipt.get("artifact_file")
    if declared_path is not None and declared_path != image_relative:
        raise ValueError(f"{expected_specimen} build receipt path changed")
    if (not image_path.is_file() or image_path.stat().st_size != expected_bytes or
            _sha256(image_path) != expected_hash):
        raise ValueError(f"{expected_specimen} image size/hash differs from its build receipt")
    return {
        "specimen": expected_specimen,
        "receipt_file": _relative(receipt_path),
        "receipt_sha256": _sha256(receipt_path),
        "image_file": _relative(image_path),
        "image_sha256": expected_hash,
        "image_bytes": image_path.stat().st_size,
    }


def _validate_source_target(entry: dict[str, Any]) -> None:
    receipt = _read_json(_repo_path(entry["receipt_file"], "TX 0.1.21 build receipt"),
                         "TX 0.1.21 build receipt")
    settings = receipt.get("settings", {})
    sources = receipt.get("source_sha256", {})
    if (receipt.get("specimen") != "tx-fixed-2412-armreadback-0.1.21" or
            receipt.get("sha256") != _LONG_CODE_TX_PROFILE_021["image_sha256"] or
            settings.get("cpu_hz") != "80000000L" or
            settings.get("report_arm_readback") is not True or
            settings.get("report_phy_xtal_selector") is not True):
        raise ValueError("TX 0.1.21 receipt does not bind the gate-off/readback pilot build")
    for relative in ("specimens/tx/platformio.ini", "specimens/tx/src/main.cpp"):
        source = _repo_path(relative, "TX 0.1.21 source")
        expected = sources.get(relative)
        if not isinstance(expected, str) or _source_sha256(source) != expected.upper():
            raise ValueError(f"TX 0.1.21 source hash differs from build receipt: {relative}")
    if entry["image_sha256"] != _LONG_CODE_TX_PROFILE_021["image_sha256"]:
        raise ValueError("TX 0.1.21 image does not match the registered pilot profile SHA-256")


def _artifacts() -> dict[str, Any]:
    smoke = _validate_bank_artifacts()
    bank = smoke["bank_target"]
    receiver_receipt = _read_json(_repo_path(bank["build_receipt_file"], "BANK32 build receipt"),
                                  "BANK32 build receipt")
    if (receiver_receipt.get("specimen") != "rawburst-bank-runtime-0.1.2" or
            bank["image_sha256"] != "7623135E21CBCD16953AA87D526FA856AE25F3325A30F5F9BA324C334282FB00"):
        raise ValueError("BANK32 receiver target is not the frozen 0.1.2 image")
    source_target = _build_entry(*ARTIFACT_SPECS["source_target"])
    _validate_source_target(source_target)
    restore_a = _build_entry(*ARTIFACT_SPECS["restore_A"])
    restore_a_receipt = _read_json(_repo_path(restore_a["receipt_file"], "Board A restore receipt"),
                                   "Board A restore receipt")
    if (restore_a_receipt.get("settings", {}).get("cpu_hz") != "80000000L" or
            restore_a["image_sha256"] != "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"):
        raise ValueError("Board A restore image is not the frozen rawburst 0.1.3 build")
    return {
        "receiver_target": bank,
        "source_target": source_target,
        "restore_A": restore_a,
        "restore_B": smoke["source_off_B"],
        "restore_C": smoke["restore_C"],
    }


def _write_frozen(path: Path, plan: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    path.chmod(0o444)


def freeze(output_path: Path, preflight_collection_path: Path, seed: int | None = None,
           *, now_utc: datetime | None = None) -> dict[str, Any]:
    output_path = _repo_path(output_path, "preregistration output")
    preflight_path = _repo_path(preflight_collection_path, "preflight collection")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite preregistration: {output_path}")
    if output_path.parent.exists() and any(output_path.parent.iterdir()):
        raise ValueError("experiment directory must be empty; keep fresh preflight elsewhere")
    now = datetime.now(timezone.utc) if now_utc is None else now_utc
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("freeze time must be timezone-aware")
    now = now.astimezone(timezone.utc)
    selected_seed = secrets.randbits(64) if seed is None else seed
    if not isinstance(selected_seed, int) or isinstance(selected_seed, bool) or not 0 <= selected_seed < 2**64:
        raise ValueError("seed must be an unsigned 64-bit integer")

    preflight, preflight_bindings = _validate_preflight(preflight_path, now_utc=now)
    artifacts = _artifacts()
    implementation_hashes: dict[str, str] = {}
    for relative in IMPLEMENTATION_FILES:
        path = _repo_path(relative, f"implementation source {relative}")
        if not path.is_file():
            raise ValueError(f"required implementation source is missing: {relative}")
        implementation_hashes[relative] = _source_sha256(path)
    schedule = expected_schedule(selected_seed)
    schedule_seed = f"{selected_seed:016X}"
    repo_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                               capture_output=True, text=True).stdout.strip()
    run_dir = output_path.parent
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
        },
        "scientific_question": (
            "For each receiver separately, do four fixed 100 ms-row 31-chip code captures "
            "score |r|>=0.80 under the bounded TX 0.1.21 pilot while all four source-off "
            "and all four ARM-only controls remain below the same frozen threshold?"),
        "hypotheses": {
            "H1": "bounded-active fixed-code association is reproducible on each receiver",
            "H0": "bounded-active scores do not separate from either matched control on one or both receivers",
        },
        "preflight": {
            "created_utc": preflight["created_utc"],
            "max_age_seconds_at_run": MAX_PREFLIGHT_AGE_S,
            "collection": preflight_bindings["collection"],
            "board_receipts": preflight_bindings["boards"],
        },
        "boards": preflight["boards"],
        "ports": {alias: preflight["boards"][alias]["port_at_preflight"] for alias in "ABC"},
        "usb_identity_sha256_by_alias": {
            alias: preflight["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "artifacts": artifacts,
        "implementation_file_sha256_normalized_lf": implementation_hashes,
        "schedule_seed": schedule_seed,
        "schedule": schedule,
        "replication": {
            "randomized_blocks": BLOCKS,
            "receiver_aliases": list(RECEIVERS),
            "conditions": list(CONDITIONS),
            "banks_per_receiver_condition": 4,
            "total_banks": CAPTURE_COUNT,
            "randomization": "within each block, shuffle the three conditions and independently shuffle A/C order within each paired condition",
            "replacement_or_retry": "none; stop after first failed capture/source/control gate",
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
        "source_profile": _LONG_CODE_TX_PROFILE_021,
        "source_protocol": {
            "source_off": "status before and after only; no ARM, START, or ESTOP command",
            "arm_only": "ARM LOW_POWER_ISM_2412 before BANK GO; no START; after completed bank send ESTOP and verify stopped/off",
            "bounded_active": "ARM; TX START LONG_CODE_PILOT after BANKREADY; require exact ACK; then BANK GO; require exact natural 31-symbol DONE and final OFF status",
            "start_ack_flush_precedes_chip0": True,
            "ack_to_go_min_ms": 10,
            "ack_to_go_target_ms": 25,
            "ack_to_go_max_ms": 50,
            "start_write_to_go_max_ms": 90,
            "go_write_to_bankstart_receipt_max_ms": 15,
            "timing_scope": "host monotonic command/serial-path brackets plus receiver CPU-local row schedule; no shared RF/sample clock or RF-edge calibration",
            "row0_phase_model_ms_after_chip0": [20, 67.5],
            "modeled_only": True,
        },
        "analysis": {
            "metric": "absolute Pearson correlation of q rows 0..30 against the fixed code",
            "threshold": CORRELATION_THRESHOLD,
            "alignment_search": False,
            "polarity_search": "absolute value only",
            "guard_row_31_included": False,
            "same_detector_applied_to": list(CONDITIONS),
            "receiver_outcomes": "separate; no pooling",
            "receiver_pass_rule": "all 4 bounded-active scores >=0.80 and all 8 source-off/ARM-only scores <0.80 for that receiver",
            "threshold_interpretation": "synthetic-method gate, not a physical false-alarm calibration",
        },
        "resource_limits": {
            "max_bounded_active_events": MAX_ACTIVE_EVENTS,
            "commanded_duration_per_event_ms": ACTIVE_DURATION_MS,
            "maximum_commanded_gate_on_total_ms": COMMAND_GATE_ON_CAP_MS,
            "firmware_hard_stop_ms": 3300,
            "source_off_recovery": "ESTOP on any incomplete/failed non-source-off event; natural completion must report TX_STOPPED safe-off",
        },
        "independent_gates": {
            "acquisition_integrity": "count/CRC/SHA/guard/overrun/lease/row schedule/receiver safe-off per bank",
            "source_association": "fixed scorer and receiver-specific active-vs-control rule",
            "source_event": "exact profile, ACK/DONE, explicit source-off states, event/control match, and bounded host timing",
            "interpretation": "relative code-domain association only; no RF power, RF edge, or sample-rate calibration",
            "restoration": "exact A/B/C restore image write/readback plus final all-board radio-off verification",
        },
        "stop_criteria": [
            "any identity/port ambiguity or fresh preflight/profile mismatch",
            "any target/current restore image readback differs from the frozen exact artifact before first flash",
            "any firmware/profile/image readback, acquisition-integrity, source ACK/DONE, or timing gate fails",
            "any source status is not exact stopped/off or any condition contains an action from another condition",
            "any active command would exceed 8 events or 24.8 s commanded duration",
            "no retries, replacement captures, threshold changes, alignment search, or A/C pooling",
        ],
        "restoration_policy": {
            "restore_all_boards": ["A", "B", "C"],
            "restore_after_any_target_flash_attempt": True,
            "restore_on_pass_failure_or_interrupt": True,
            "exact_app_image_readback_required": True,
            "final_radio_off_required": True,
            "host_interruption_command": (
                "python tools/run_raw32_longcode_pilot.py --plan <frozen-preregistration.json> "
                "--restore-only --installation-checkpoint <plan-directory>/installation.json"),
            "recovery_order": "identity-check A/B/C; attempt source ESTOP; attempt receiver OFF; "
                              "flash exact B/A/C restore images even if Board B status/ESTOP fails; "
                              "verify readback and final all-board radio-off",
        },
        "scope": {
            "hardware": "three positively identified ESP8266 boards only",
            "source_alias": "B",
            "receiver_aliases": list(RECEIVERS),
            "other_endpoints_opened": [],
            "transmit_band": "2.4 GHz ISM channel 1 / 2412 MHz only",
            "custom_tx_default": "disabled; runner requires explicit operator confirmation",
            "ambient_rf_measurement": False,
        },
        "outputs": {
            "root": _relative(run_dir),
            "preregistration": _relative(output_path),
            "installation": _relative(run_dir / "installation.json"),
            "run": _relative(run_dir / "run.json"),
            "analysis": _relative(run_dir / "analysis.json"),
            "restoration": _relative(run_dir / "restoration.json"),
            "restoration_recovery": _relative(run_dir / "restoration-recovery.json"),
        },
    }
    _write_frozen(output_path, plan)
    return plan


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-collection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=lambda value: int(value, 0),
                        help="unsigned 64-bit schedule seed (decimal or 0x-prefixed)")
    args = parser.parse_args()
    plan = freeze(args.output, args.preflight_collection, args.seed)
    print(json.dumps({
        "result": plan["result"],
        "preregistration_file": plan["outputs"]["preregistration"],
        "schedule_seed": plan["schedule_seed"],
        "capture_count": len(plan["schedule"]),
        "active_event_count": sum(row["condition"] == "bounded-active" for row in plan["schedule"]),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
