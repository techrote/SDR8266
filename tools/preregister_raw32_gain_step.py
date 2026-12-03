#!/usr/bin/env python3
"""Freeze a balanced 36-bank RAW32 gain-step experiment."""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "python"))

from preregister_raw32_q_transfer import _validate_preflight  # noqa: E402

PLAN_SCHEMA = "sdr8266-raw32-gain-step-preregistration/2"
RUN_SCHEMA = "sdr8266-raw32-gain-step-run/1"
FIXED_LAYOUT_SCHEMA = "sdr8266-raw32-fixed-layout/1"
MISSION = "SDR8266-RX-RAW32-GAIN-STEP-001"
GAINS = (0, 1, 2)
CONDITIONS = ("source-off", "arm-only", "bounded-active")
BLOCKS = 4
CAPTURES_PER_CELL = 4
CAPTURE_COUNT = len(GAINS) * len(CONDITIONS) * CAPTURES_PER_CELL
ACTIVE_EVENTS = len(GAINS) * CAPTURES_PER_CELL
ACTIVE_DURATION_MS = 3_100
COMMAND_GATE_ON_CAP_MS = ACTIVE_EVENTS * ACTIVE_DURATION_MS
MAX_PREFLIGHT_AGE_S = 30 * 60
OPERATOR_CONFIRMATION = "RUN-BOUNDED-2412-GAIN-STEP"
_SHA256_RE = re.compile(r"[0-9A-Fa-f]{64}\Z")

# Add the target builder's exact files when its path is finalized. This closure
# already binds the full host contract and its independent endpoint scorer.
IMPLEMENTATION_FILES = (
    "python/sdr8266/rawburst_gain_step_capture.py",
    "python/sdr8266/raw32_gain_step_analysis.py",
    "python/sdr8266/raw32_longcode_bank.py",
    "python/sdr8266/rawburst_longcode_bank.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "python/sdr8266/pilot.py",
    "specimens/rawburst019gainstep/platformio.ini",
    "specimens/rawburst019gainstep/src/main.cpp",
    "tools/build_rawburst_gain_bank.py",
    "tests/test_build_rawburst_gain_bank.py",
    "specimens/tx/platformio.ini",
    "specimens/tx/src/main.cpp",
    "tools/prepare_raw32_preflight.py",
    "tools/preregister_raw32_q_transfer.py",
    "tools/run_raw32_longcode_bank_smoke.py",
    "tools/run_raw32_longcode_pilot.py",
    "tools/preregister_raw32_gain_step.py",
    "tools/run_raw32_gain_step.py",
    "tools/verify_raw32_gain_step.py",
    "tools/analyze_raw32_gain_step.py",
    "tests/test_raw32_gain_step_campaign.py",
    "tests/test_raw32_gain_step_analysis.py",
)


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


def _map_elf_sha256(receipt: dict[str, Any]) -> str:
    """Return the map's ELF digest across the two established receipt schemas.

    Static-map receipts use ``elf_sha256``; some target build receipts use
    ``target_elf_sha256``. If both names occur, require them to agree so an
    ambiguous map cannot qualify a different ELF.
    """
    values = [receipt[key] for key in ("elf_sha256", "target_elf_sha256")
              if key in receipt]
    if not values or any(not isinstance(value, str) or
                         _SHA256_RE.fullmatch(value) is None for value in values):
        raise ValueError("gain-step map receipt must contain a valid ELF SHA-256")
    normalized = {value.upper() for value in values}
    if len(normalized) != 1:
        raise ValueError("gain-step map receipt contains conflicting ELF SHA-256 values")
    return normalized.pop()


def _validate_map_elf_binding(receipt: dict[str, Any], target_elf_sha256: Any) -> None:
    if (not isinstance(target_elf_sha256, str) or
            _SHA256_RE.fullmatch(target_elf_sha256) is None or
            _map_elf_sha256(receipt) != target_elf_sha256.upper()):
        raise ValueError("candidate static map receipt does not qualify the exact built ELF")


def _validate_target_map_receipt(receipt: dict[str, Any],
                                 target_elf_sha256: Any) -> None:
    geometry = receipt.get("geometry_validation")
    if (receipt.get("schema") != "sdr8266-rawburst-bank-runtime-map/1" or
            receipt.get("claim_class") != "TARGET-LAYOUT" or
            receipt.get("result") != "PASS" or not isinstance(geometry, dict) or
            geometry.get("result") != "PASS"):
        raise ValueError("candidate static map receipt is not a passing target-layout qualification")
    _validate_map_elf_binding(receipt, target_elf_sha256)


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


def validate_fixed_layout_record(value: Any) -> dict[str, Any]:
    """Validate the measured, structured source/receiver placement record.

    The record is stored unchanged in the frozen plan. Numeric fields must be
    JSON numbers (booleans and numeric strings are rejected), and descriptive
    fields must contain concrete observations rather than placeholders.
    """
    if not isinstance(value, dict):
        raise ValueError("fixed_layout must be a structured JSON object")
    expected_top = {
        "schema", "height_reference", "source", "receiver", "separation",
        "bearing_zero_axis", "cable_routing", "nearby_conductors",
        "placement_procedure", "fixation_method",
    }
    if set(value) != expected_top:
        missing = sorted(expected_top - set(value))
        extra = sorted(set(value) - expected_top)
        raise ValueError(f"fixed_layout fields differ from schema; missing={missing}, extra={extra}")
    if value.get("schema") != FIXED_LAYOUT_SCHEMA:
        raise ValueError(f"fixed_layout schema must be {FIXED_LAYOUT_SCHEMA}")

    def description(item: Any, label: str) -> None:
        if not isinstance(item, str) or len(item.strip()) < 8:
            raise ValueError(f"fixed_layout {label} must be a concrete description of at least 8 characters")
        normalized = item.strip().casefold()
        placeholders = ("unknown", "tbd", "todo", "n/a", "not measured", "not recorded")
        if any(token in normalized for token in placeholders):
            raise ValueError(f"fixed_layout {label} cannot contain an unknown or placeholder value")

    def finite_number(item: Any, label: str, *, minimum: float,
                      maximum: float | None = None) -> None:
        try:
            finite = math.isfinite(item)
        except (OverflowError, TypeError):
            finite = False
        if (isinstance(item, bool) or not isinstance(item, (int, float)) or
                not finite or item < minimum or
                (maximum is not None and item >= maximum)):
            bound = f"[{minimum}, {maximum})" if maximum is not None else f">= {minimum}"
            raise ValueError(f"fixed_layout {label} must be a finite JSON number {bound}")

    description(value.get("height_reference"), "height_reference")
    for alias, field in (("B", "source"), ("A", "receiver")):
        board = value.get(field)
        if not isinstance(board, dict) or set(board) != {
                "board_alias", "reference_point", "height_m", "orientation"}:
            raise ValueError(f"fixed_layout {field} must contain alias, reference_point, height_m, and orientation")
        if board.get("board_alias") != alias:
            raise ValueError(f"fixed_layout {field}.board_alias must be {alias}")
        description(board.get("reference_point"), f"{field}.reference_point")
        finite_number(board.get("height_m"), f"{field}.height_m", minimum=0.0)
        description(board.get("orientation"), f"{field}.orientation")

    separation = value.get("separation")
    if not isinstance(separation, dict) or set(separation) != {
            "distance_m", "measurement_method", "from_reference_point",
            "to_reference_point", "bearing_degrees", "bearing_convention"}:
        raise ValueError("fixed_layout separation fields are incomplete or unknown")
    finite_number(separation.get("distance_m"), "separation.distance_m", minimum=0.0)
    if separation.get("distance_m") == 0:
        raise ValueError("fixed_layout separation.distance_m must be greater than zero")
    description(separation.get("measurement_method"), "separation.measurement_method")
    if separation.get("from_reference_point") != value["source"]["reference_point"]:
        raise ValueError("fixed_layout separation.from_reference_point must match Board B source reference_point")
    if separation.get("to_reference_point") != value["receiver"]["reference_point"]:
        raise ValueError("fixed_layout separation.to_reference_point must match Board A receiver reference_point")
    finite_number(separation.get("bearing_degrees"), "separation.bearing_degrees",
                  minimum=0.0, maximum=360.0)
    conventions = {
        "clockwise_from_true_north_receiver_to_source",
        "clockwise_from_magnetic_north_receiver_to_source",
        "clockwise_from_local_axis_receiver_to_source",
    }
    bearing_convention = separation.get("bearing_convention")
    if not isinstance(bearing_convention, str) or bearing_convention not in conventions:
        raise ValueError("fixed_layout separation.bearing_convention must explicitly define clockwise receiver-to-source bearing")
    if bearing_convention.endswith("local_axis_receiver_to_source"):
        description(value.get("bearing_zero_axis"), "bearing_zero_axis")
    elif value.get("bearing_zero_axis") is not None:
        raise ValueError("fixed_layout bearing_zero_axis is allowed only with the local-axis bearing convention")

    routing = value.get("cable_routing")
    if not isinstance(routing, dict) or set(routing) != {"source", "receiver"}:
        raise ValueError("fixed_layout cable_routing must describe both source and receiver cable paths")
    description(routing.get("source"), "cable_routing.source")
    description(routing.get("receiver"), "cable_routing.receiver")

    conductors = value.get("nearby_conductors")
    if not isinstance(conductors, dict) or set(conductors) != {"none_observed", "items"}:
        raise ValueError("fixed_layout nearby_conductors must explicitly inventory observed conductors or mark none_observed")
    if not isinstance(conductors.get("none_observed"), bool) or not isinstance(conductors.get("items"), list):
        raise ValueError("fixed_layout nearby_conductors needs a boolean none_observed and an items list")
    items = conductors["items"]
    if conductors["none_observed"]:
        if items:
            raise ValueError("fixed_layout nearby_conductors items must be empty when none_observed is true")
    else:
        if not items:
            raise ValueError("fixed_layout nearby_conductors must list at least one observed conductor or set none_observed true")
        for index, item in enumerate(items):
            if not isinstance(item, dict) or set(item) != {"description", "location_relative_to_layout"}:
                raise ValueError(f"fixed_layout nearby_conductors.items[{index}] fields are incomplete or unknown")
            description(item.get("description"), f"nearby_conductors.items[{index}].description")
            description(item.get("location_relative_to_layout"),
                        f"nearby_conductors.items[{index}].location_relative_to_layout")

    description(value.get("placement_procedure"), "placement_procedure")
    description(value.get("fixation_method"), "fixation_method")
    return value


def expected_schedule(seed: int) -> list[dict[str, Any]]:
    """Return four independently randomized blocks of all nine gain/state cells."""
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**64:
        raise ValueError("schedule seed must be an unsigned 64-bit integer")
    rng = random.Random(seed)
    schedule: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCKS + 1):
        cells = [(gain, condition) for gain in GAINS for condition in CONDITIONS]
        rng.shuffle(cells)
        for gain, condition in cells:
            sequence += 1
            schedule.append({
                "sequence": sequence,
                "block": block,
                "capture_id": f"GS{sequence:02d}",
                "gain_index": gain,
                "condition": condition,
            })
    validate_schedule(schedule, seed)
    return schedule


def validate_schedule(schedule: Any, seed: int) -> None:
    expected = expected_schedule_unchecked(seed)
    if schedule != expected:
        raise ValueError("schedule differs from the deterministic seeded block randomization")
    if len(schedule) != CAPTURE_COUNT:
        raise ValueError(f"the frozen gain-step schedule must contain exactly {CAPTURE_COUNT} banks")
    for gain in GAINS:
        for condition in CONDITIONS:
            rows = [row for row in schedule
                    if row["gain_index"] == gain and row["condition"] == condition]
            if len(rows) != CAPTURES_PER_CELL:
                raise ValueError(f"gain {gain}/{condition} must contain four captures")
    for block in range(1, BLOCKS + 1):
        rows = [row for row in schedule if row["block"] == block]
        cells = {(row["gain_index"], row["condition"]) for row in rows}
        if len(rows) != len(GAINS) * len(CONDITIONS) or cells != {
                (gain, condition) for gain in GAINS for condition in CONDITIONS}:
            raise ValueError(f"block {block} must contain each gain/state cell exactly once")
    if sum(row["condition"] == "bounded-active" for row in schedule) != ACTIVE_EVENTS:
        raise ValueError("schedule active-event count differs from the 37.2 s hard cap")


def expected_schedule_unchecked(seed: int) -> list[dict[str, Any]]:
    if not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed < 2**64:
        raise ValueError("schedule seed must be an unsigned 64-bit integer")
    rng = random.Random(seed)
    result: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCKS + 1):
        cells = [(gain, condition) for gain in GAINS for condition in CONDITIONS]
        rng.shuffle(cells)
        for gain, condition in cells:
            sequence += 1
            result.append({
                "sequence": sequence,
                "block": block,
                "capture_id": f"GS{sequence:02d}",
                "gain_index": gain,
                "condition": condition,
            })
    return result


def _freeze_file(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, sort_keys=True) + "\n"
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


def freeze(output_path: Path, preflight_collection_path: Path,
           fixed_layout_record: dict[str, Any],
           seed: int | None = None, *, now_utc: datetime | None = None,
           candidate_build_receipt_path: Path | None = None,
           candidate_image_path: Path | None = None) -> dict[str, Any]:
    """Freeze a 36-bank plan against a fresh three-board preflight and artifacts.

    Candidate artifact names are supplied explicitly so the plan binds the
    exact builder output once the isolated candidate build has been qualified.
    """
    output_path = _repo_path(output_path, "preregistration output")
    preflight_path = _repo_path(preflight_collection_path, "preflight collection")
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite preregistration: {output_path}")
    if output_path.parent.exists() and any(output_path.parent.iterdir()):
        raise ValueError("experiment directory must be empty; keep fresh preflight elsewhere")
    fixed_layout_record = validate_fixed_layout_record(fixed_layout_record)
    now = datetime.now(timezone.utc) if now_utc is None else now_utc
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("freeze time must be timezone-aware")
    now = now.astimezone(timezone.utc)
    selected_seed = secrets.randbits(64) if seed is None else seed
    schedule = expected_schedule(selected_seed)

    preflight, bindings = _validate_preflight(preflight_path, now_utc=now)
    if (preflight["boards"]["A"]["preflight_profile"]["version"] != "0.1.3" or
            preflight["boards"]["B"]["preflight_profile"]["version"] != "0.1.18" or
            preflight["boards"]["C"]["preflight_profile"]["version"] != "0.1.5"):
        raise ValueError("preflight profile differs from original A/B/C gain-step restore state")

    if candidate_build_receipt_path is None:
        candidate_build_receipt_path = Path(
            "evidence/build/rawburst-bank32-gain-0.1.0-20261202.json")
    if candidate_image_path is None:
        candidate_image_path = Path(
            "dist/rawburst-bank32-gain-0.1.0/sdr8266-rawburst-bank32-gain-0.1.0.bin")
    candidate_receipt_path = _repo_path(candidate_build_receipt_path,
                                        "gain-step candidate build receipt")
    candidate_image = _repo_path(candidate_image_path, "gain-step candidate image")
    candidate_receipt = _read_json(candidate_receipt_path, "gain-step candidate build receipt")
    if (candidate_receipt.get("result") != "PASS" or
            candidate_receipt.get("claim_class") != "TARGET-BUILD" or
            candidate_receipt.get("image_header_and_checksum") != "PASS" or
            candidate_receipt.get("schema") != "sdr8266-rawburst-gain-bank-build/1" or
            candidate_receipt.get("specimen") != "rawburst-bank32-gain-0.1.0"):
        raise ValueError("candidate build receipt must prove a passing target build")
    if (candidate_receipt.get("settings", {}).get("reported_version") != "BANK32-GAIN-0.1.0" or
            "-D SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS=1" not in
            candidate_receipt.get("settings", {}).get("build_flags", [])):
        raise ValueError("candidate receipt does not bind the gain-step BANK32 build profile")
    if (candidate_receipt.get("settings", {}).get("environment") !=
            "rawburst019gainstep080raw32_bank32_gain" or
            candidate_receipt.get("settings", {}).get("cpu_hz") != "80000000L" or
            candidate_receipt.get("settings", {}).get("serial_baud") != "115200" or
            candidate_receipt.get("settings", {}).get("transmit_path") != "NOT-PRESENT"):
        raise ValueError("candidate receipt differs from the frozen receive-only 80 MHz profile")
    candidate_source = _repo_path(candidate_receipt.get("source_file", ""),
                                  "gain-step candidate source")
    candidate_platformio = _repo_path(candidate_receipt.get("platformio_file", ""),
                                      "gain-step PlatformIO profile")
    builder_file = _repo_path(candidate_receipt.get("build_tool_file", ""),
                              "gain-step builder")
    if (candidate_receipt.get("source_sha256_normalized_lf") != _source_sha256(candidate_source) or
            candidate_receipt.get("platformio_sha256_normalized_lf") !=
            _source_sha256(candidate_platformio) or
            candidate_receipt.get("build_tool_sha256") != _sha256(builder_file)):
        raise ValueError("candidate build receipt source/platform/builder hashes are stale")
    candidate_sha = str(candidate_receipt.get("artifact_sha256") or
                        candidate_receipt.get("sha256", "")).upper()
    candidate_bytes = candidate_receipt.get("artifact_bytes") or candidate_receipt.get("bytes")
    if (not candidate_image.is_file() or not isinstance(candidate_bytes, int) or
            candidate_image.stat().st_size != candidate_bytes or
            _sha256(candidate_image) != candidate_sha):
        raise ValueError("candidate image does not match its exact build receipt")
    declared_image = candidate_receipt.get("artifact_file")
    candidate_rel = _relative(candidate_image)
    if declared_image is not None and declared_image != candidate_rel:
        raise ValueError("candidate image path differs from its build receipt")
    expected_map_path = _repo_path(
        "evidence/build/rawburst-bank32-gain-0.1.0-20261202-map.json",
        "gain-step target map receipt")
    map_path_value = candidate_receipt.get("map_receipt_file")
    map_sha_value = candidate_receipt.get("map_receipt_sha256")
    if map_path_value != _relative(expected_map_path) or not expected_map_path.is_file() or \
            _sha256(expected_map_path) != map_sha_value:
        raise ValueError("candidate target map receipt is missing or differs from build receipt")
    map_receipt = _read_json(expected_map_path, "gain-step target map receipt")
    _validate_target_map_receipt(map_receipt,
                                 candidate_receipt.get("target_elf_sha256"))

    # The runtime's version, build flags and board configuration are checked
    # again by the live runner against this receipt; the host freezes its hash.
    candidate = {
        "specimen": candidate_receipt.get("specimen"),
        "receipt_file": _relative(candidate_receipt_path),
        "receipt_sha256": _sha256(candidate_receipt_path),
        "image_file": candidate_rel,
        "image_sha256": candidate_sha,
        "image_bytes": candidate_bytes,
        "firmware_version": "BANK32-GAIN-0.1.0",
        "map_receipt_file": _relative(expected_map_path),
        "map_receipt_sha256": _sha256(expected_map_path),
    }

    # The source and restore artifacts reuse already-qualified exact images.
    from sdr8266.raw32_longcode_bank import _LONG_CODE_TX_PROFILE_021  # noqa: E402

    fixed_artifacts = {
        "source_target": ("evidence/build/tx-fixed-2412-armreadback-0.1.21.json",
                          "dist/tx-armreadback-0.1.21/sdr8266-tx-fixed-2412-armreadback-0.1.21.bin",
                          "tx-fixed-2412-armreadback-0.1.21"),
        "restore_A": ("evidence/build/rx-rawburst-0.1.3.json",
                      "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
                      "rx-rawburst-0.1.3"),
        "restore_B": ("evidence/build/tx-fixed-2412-0.1.18.json",
                      "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
                      "tx-fixed-2412-0.1.18"),
    }
    artifacts: dict[str, Any] = {"receiver_target": candidate}
    for key, (receipt_name, image_name, specimen) in fixed_artifacts.items():
        receipt_path = _repo_path(receipt_name, f"{key} build receipt")
        image_path = _repo_path(image_name, f"{key} image")
        receipt = _read_json(receipt_path, f"{key} build receipt")
        if receipt.get("result") != "PASS" or receipt.get("specimen") != specimen:
            raise ValueError(f"{key} does not identify the exact required build")
        sha = str(receipt.get("artifact_sha256") or receipt.get("sha256", "")).upper()
        size = receipt.get("artifact_bytes") or receipt.get("bytes")
        if not image_path.is_file() or image_path.stat().st_size != size or _sha256(image_path) != sha:
            raise ValueError(f"{key} image differs from its exact build receipt")
        artifacts[key] = {
            "specimen": specimen,
            "receipt_file": _relative(receipt_path),
            "receipt_sha256": _sha256(receipt_path),
            "image_file": _relative(image_path),
            "image_sha256": sha,
            "image_bytes": size,
        }
    source_receipt = _read_json(_repo_path(artifacts["source_target"]["receipt_file"],
                                          "TX 0.1.21 receipt"), "TX 0.1.21 receipt")
    if (source_receipt.get("sha256") != _LONG_CODE_TX_PROFILE_021["image_sha256"] or
            artifacts["source_target"]["image_sha256"] != _LONG_CODE_TX_PROFILE_021["image_sha256"]):
        raise ValueError("source target differs from the registered TX 0.1.21 long-code profile")
    if (artifacts["restore_A"]["image_sha256"] !=
            "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"):
        raise ValueError("Board A restore image is not the frozen RAWBURST 0.1.3 profile")

    implementation_hashes = {}
    for relative in IMPLEMENTATION_FILES:
        source = _repo_path(relative, f"implementation source {relative}")
        if not source.is_file():
            raise ValueError(f"required implementation source is missing: {relative}")
        implementation_hashes[relative] = _source_sha256(source)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()
    output_dir = output_path.parent
    seed_text = f"{selected_seed:016X}"
    assignments = [
        {"capture_id": row["capture_id"], "gain_index": row["gain_index"],
         "state": row["condition"]}
        for row in schedule
    ]
    plan = {
        "schema": PLAN_SCHEMA,
        "mission": MISSION,
        "claim_class": "PHYSICAL-EXPERIMENT-PLAN",
        "result": "NOT-RUN",
        "created_utc": now.isoformat(),
        "repository_head_at_freeze": head,
        "immutability": {"exclusive_create": True, "filesystem_read_only_after_freeze": True,
                         "any_content_change_invalidates_plan": True},
        "scientific_question": (
            "Under one fixed controlled-source arrangement, do readback-verified relative "
            "PBUS gain profiles 1 or 2 produce repeatable signed-10 lane codes outside "
            "the signed-9 interval during bounded-active long-code captures, with no such "
            "codes in source-off or ARM-only controls?"),
        "fixed_layout": fixed_layout_record,
        "hypotheses": {
            "H1": "at gain 1 or 2, outside-signed-9 lane codes recur in at least two active captures, remain absent from all controls and all gain-0 captures, and fixed-code association passes",
            "H0": "the fixed gain-step discriminator is not met; a no-expansion result remains inconclusive between sign extension, clamp and other transformations",
        },
        "preflight": {
            "created_utc": preflight["created_utc"],
            "max_age_seconds_at_run": MAX_PREFLIGHT_AGE_S,
            "collection": bindings["collection"],
            "board_receipts": bindings["boards"],
        },
        "boards": preflight["boards"],
        "ports": {alias: preflight["boards"][alias]["port_at_preflight"] for alias in "ABC"},
        "usb_identity_sha256_by_alias": {
            alias: preflight["boards"][alias]["usb_identity_sha256"] for alias in "ABC"},
        "artifacts": artifacts,
        "implementation_file_sha256_normalized_lf": implementation_hashes,
        "schedule_seed": seed_text,
        "schedule": schedule,
        "assignments": assignments,
        "replication": {
            "randomized_blocks": BLOCKS,
            "gain_indices": list(GAINS),
            "conditions": list(CONDITIONS),
            "captures_per_gain_condition_cell": CAPTURES_PER_CELL,
            "total_banks": CAPTURE_COUNT,
            "randomization": "within each of four blocks, all nine gain/state cells are independently shuffled without replacement",
            "replacement_or_retry": "none; stop after first failed capture/source/control gate",
        },
        "receiver_profile": {
            "alias": "A",
            "firmware": "sdr8266-rawburst",
            "version": "BANK32-GAIN-0.1.0",
            "cpu_mhz": 80,
            "baud": 115200,
            "channel": 1,
            "center_mhz": 2412,
            "rx_pll_offset_units": 0,
            "rows": 32,
            "samples_per_row": 64,
            "rows_0_30_role": "fixed long-code chips 0..30",
            "row_31_role": "guard only; excluded from score",
            "first_row_us": 1000,
            "row_period_us": 100000,
            "maximum_row_lateness_us": 1000,
            "gain_profiles": {
                "0": {"pbus_b3_a1": 0, "pbus_b3_a2": 6},
                "1": {"pbus_b3_a1": 0, "pbus_b3_a2": 14},
                "2": {"pbus_b3_a1": 0, "pbus_b3_a2": 22},
                "scope": "readback-verified uncalibrated PBUS profile indices; not dB or RF power",
            },
        },
        "source_profile": _LONG_CODE_TX_PROFILE_021,
        "source_protocol": {
            "source_off": "Board B TX 0.1.21 status before and after only; no ARM, START, or ESTOP command",
            "arm_only": "TX 0.1.21 ARM before BANK GO; no START; after completed bank send ESTOP and verify stopped/off",
            "bounded_active": "TX 0.1.21 ARM; start fixed LONG_CODE_PILOT after BANKREADY; require exact ACK; then BANK GO; require natural 31-symbol DONE and final OFF status",
            "active_event_duration_ms": ACTIVE_DURATION_MS,
            "source_start_count": ACTIVE_EVENTS,
            "host_timing_scope": "monotonic command/serial path plus receiver CPU-local row schedule; no shared RF/sample clock or RF-edge calibration",
            "ack_to_go_ms": [10, 50],
            "start_write_to_go_max_ms": 90,
            "go_write_to_bankstart_max_ms": 15,
        },
        "analysis": {
            "endpoint_discriminator": "outside signed-9 iff either lane's bit9 differs from bit8, rows 0..30 only",
            "endpoint_positive_rule": "at gain 1 or 2: any outside code in at least 2/4 active captures, none in all 8 same-gain controls, and none in any of the 12 gain-0 captures (baseline active plus controls); all controls across experiment endpoint-free; integrity and source-event eligibility pass",
            "source_association": "for an endpoint interpretation, same-gain |r|>=0.80 in all 4 active captures and below 0.80 in all 8 same-gain controls; fixed zero-lag rows 0..30 scorer, no alignment/polarity change",
            "threshold_kind": "synthetic-method qualification only; not a physical false-alarm calibration",
            "no_positive_disposition": "INCONCLUSIVE",
            "interpretation_limit": "sample-code support under tested relative profile settings only; no ADC, clipping, calibrated dB, RF level, sample-clock, or RF edge claim",
        },
        "resource_limits": {
            "max_bounded_active_events": ACTIVE_EVENTS,
            "commanded_duration_per_event_ms": ACTIVE_DURATION_MS,
            "maximum_commanded_gate_on_total_ms": COMMAND_GATE_ON_CAP_MS,
            "firmware_hard_stop_ms": 3300,
            "no_custom_tx_on_receiver": True,
        },
        "independent_gates": {
            "acquisition_integrity": "bank payload/metadata CRC and SHA, exact lengths, prefill/marker/guard/overrun/lease/row timing and receiver OFF for every bank",
            "source_event_eligibility": "TX 0.1.21 exact profile, ARM/START/DONE or ARM/ESTOP, source-off status, event/control match and bounded host timing",
            "receiver_source_association": "fixed zero-lag 31-row |r|>=0.80 screen, separate from endpoint counts and TX ACK/DONE; candidate gain requires 4/4 active above and 8/8 same-gain controls below; synthetic gate only",
            "endpoint_interpretation": "hash-bound outside-signed-9 lane-code counts, separate from source association and calibration",
            "restoration": "exact A/B app readback restoration and final radio-off verification on A/B/C; C remains unflashed",
        },
        "stop_criteria": [
            "any USB identity ambiguity, stale preflight, profile mismatch, artifact/hash mismatch or layout omission",
            "any target/current restore image readback differs from frozen artifact before first flash",
            "any firmware/profile/readback/acquisition/source ACK-DONE/timing gate fails",
            "any source status is not exact stopped/off or any condition includes an action outside that condition",
            "any active start would exceed 12 events or 37.2 seconds commanded gate-on total",
            "no retry, replacement capture, threshold change, lag search or post-hoc profile remapping",
        ],
        "restoration_policy": {
            "restore_after_any_target_flash_attempt": True,
            "restore_on_pass_failure_or_interrupt": True,
            "exact_app_image_readback_required": True,
            "final_radio_off_required": True,
            "boards_to_flash_and_restore": ["A", "B"],
            "board_C_policy": "never flash; reidentify and verify centered radio-off at final postflight",
            "recovery_order": "identity-check A/B/C; ESTOP source; receiver OFF; restore exact B/A images; verify app readbacks and all-board radio-off",
        },
        "scope": {
            "hardware": "three positively identified ESP8266 boards only",
            "receiver_alias": "A",
            "source_alias": "B",
            "untouched_alias": "C",
            "other_endpoints_opened": [],
            "transmit_band": "2.4 GHz ISM channel 1 / 2412 MHz only",
            "custom_tx_default": "disabled; runner requires explicit operator confirmation",
            "ambient_rf_measurement": False,
            "pico_hybrid_used": False,
            "s3_operated": False,
        },
        "outputs": {
            "root": _relative(output_dir),
            "preregistration": _relative(output_path),
            "installation": _relative(output_dir / "installation.json"),
            "run": _relative(output_dir / "run.json"),
            "analysis_manifest": _relative(output_dir / "analysis-manifest.json"),
            "analysis": _relative(output_dir / "analysis.json"),
            "association": _relative(output_dir / "association.json"),
            "restoration": _relative(output_dir / "restoration.json"),
            "restoration_recovery": _relative(output_dir / "restoration-recovery.json"),
        },
        "restoration_policy_source": "exact restore artifacts are frozen by this plan; runner performs one restoration attempt after any target flash attempt",
    }
    _freeze_file(output_path, plan)
    return plan


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="new preregistration.json in an otherwise empty directory")
    parser.add_argument("--preflight", type=Path, required=True,
                        help="fresh three-board status/off preflight collection.json")
    parser.add_argument("--layout-json", type=Path, required=True,
                        help="measured fixed-layout JSON record; see research/raw32-gain-step-method-20261202.md")
    parser.add_argument("--candidate-build-receipt", type=Path,
                        default=Path("evidence/build/rawburst-bank32-gain-0.1.0-20261202.json"))
    parser.add_argument("--candidate-image", type=Path,
                        default=Path("dist/rawburst-bank32-gain-0.1.0/sdr8266-rawburst-bank32-gain-0.1.0.bin"))
    parser.add_argument("--seed", type=lambda value: int(value, 0))
    args = parser.parse_args()
    try:
        layout_record = _read_json(args.layout_json, "fixed-layout record")
        plan = freeze(args.output, args.preflight, layout_record, args.seed,
                      candidate_build_receipt_path=args.candidate_build_receipt,
                      candidate_image_path=args.candidate_image)
        print(json.dumps({"result": "NOT-RUN", "plan": str(args.output),
                          "schedule_seed": plan["schedule_seed"],
                          "captures": CAPTURE_COUNT,
                          "max_commanded_active_ms": COMMAND_GATE_ON_CAP_MS}, sort_keys=True))
        return 0
    except Exception as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
