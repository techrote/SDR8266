#!/usr/bin/env python3
"""Independent stdlib replay for one BANK32 receiver-station crossover.

This verifier is intentionally separate from the production scorer. It checks
the deterministic plan/schedule, block confirmation receipts, raw capture
integrity and the frozen 0.80 zero-lag score. It does not validate physical TX
ACK/DONE semantics, source-event attribution, restoration or RF calibration.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import random
import statistics
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sdr8266-raw32-longcode-crossover-score-replay/2"
PLAN_SCHEMA = "sdr8266-raw32-longcode-crossover-plan/4"
RUN_SCHEMA = "sdr8266-raw32-longcode-crossover-run/2"
ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-crossover-analysis/2"
OFF_PROBE_SCHEMA = "sdr8266-raw32-longcode-crossover-radio-off-probe/1"
POSITION_SCHEMA = "sdr8266-raw32-longcode-crossover-position-confirmation/2"
POSITION_RECORD_SCHEMA = "sdr8266-raw32-position-record/2"
GEOMETRY_SCHEMA = "sdr8266-raw32-longcode-position-geometry/2"
POSITION_EFFECT_SCOPE = (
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
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
CODE_BITS = "1000110111010100001001011001111"
THRESHOLD = 0.80
ROWS = 32
SCORED_ROWS = 31
SAMPLES = 64
PAYLOAD_BYTES = ROWS * SAMPLES * 4
METADATA_BYTES = ROWS * 20
ROW_ZERO_US = 1_000
ROW_PERIOD_US = 100_000
MAX_LATENESS_US = 1_000
ROW_STATUS_OK = (65 << 16) | 64
PREFILL = 0x5AA
TOLERANCE = 1e-12
RECEIVERS = ("A", "C")
POSITIONS = ("P1", "P2")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
BLOCKS = 8
CAPTURES = 48
ACTIVE_EVENTS = 16
ACTIVE_DURATION_MS = 3_100
MAX_DURATION_MS = 49_600
ASSIGNMENT_RANDOMIZATION = {
    "algorithm": "seeded uniformly selected admissible order",
    "blocks_1_to_4": "two of each A/P1-C/P2 and A/P2-C/P1 assignment",
    "blocks_5_to_8": "two of each A/P1-C/P2 and A/P2-C/P1 assignment",
    "maximum_identical_assignments_consecutively": 2,
    "strict_alternation_excluded": True,
}
BASE_IMPLEMENTATION = {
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
}
EXPECTED_IMPLEMENTATION = BASE_IMPLEMENTATION | {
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
    "python/sdr8266/raw32_longcode_crossover.py",
    "tools/preregister_raw32_longcode_crossover.py",
    "tools/run_raw32_longcode_crossover.py",
    "tools/analyze_raw32_longcode_crossover.py",
    "tools/verify_raw32_longcode_crossover.py",
    "tools/preview_raw32_longcode_crossover.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/preregister_raw32_pulse_envelope.py",
    "tools/analyze_raw32_longcode_endpoint_occupancy.py",
    "tests/test_analyze_raw32_longcode_endpoint_occupancy.py",
    "tests/test_raw32_longcode_crossover.py",
    "tests/test_raw32_longcode_crossover_plan.py",
    "tests/test_raw32_longcode_crossover_runner.py",
    "tests/test_raw32_longcode_crossover_analysis.py",
}


class VerificationError(ValueError):
    """Raised for a plan, byte, receipt or score mismatch."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _bad_constant(value: str) -> None:
    raise VerificationError(f"invalid JSON numeric constant: {value}")


def _json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"),
                           object_pairs_hook=_unique_object,
                           parse_constant=_bad_constant)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VerificationError(f"cannot read {label}: {exc}") from exc
    _need(isinstance(value, dict), f"{label} must be an object")
    return value


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha_file(path: Path) -> str:
    return _sha(path.read_bytes())


def _path_inside(root: Path, relative: Any, label: str) -> Path:
    _need(isinstance(relative, str) and relative != "", f"{label} path missing")
    candidate = Path(relative)
    _need(not candidate.is_absolute(), f"{label} must use repository-relative path")
    result = (root / candidate).resolve()
    try:
        result.relative_to(root.resolve())
    except ValueError as exc:
        raise VerificationError(f"{label} escapes its allowed root") from exc
    return result


def _direct_file(run_dir: Path, value: Any, label: str) -> Path:
    _need(isinstance(value, str) and value != "", f"{label} file name missing")
    candidate = Path(value)
    _need(not candidate.is_absolute() and len(candidate.parts) == 1 and
          candidate.name == value and value not in {".", ".."},
          f"{label} must be a direct file under run directory")
    result = (run_dir / candidate).resolve()
    try:
        result.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise VerificationError(f"{label} escapes the run directory") from exc
    return result


def _schedule(seed: int) -> list[dict[str, Any]]:
    """Independently recreate the versioned crossover randomization."""
    _need(isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed < 2**64,
          "seed outside unsigned 64-bit range")
    rng = random.Random(seed)
    halves = [items for items in itertools.product((False, True), repeat=4)
              if sum(items) == 2]
    assignments = [first + second for first in halves for second in halves]
    assignments = [items for items in assignments
                   if not any(items[i] == items[i + 1] == items[i + 2]
                              for i in range(BLOCKS - 2))]
    assignments = [items for items in assignments
                   if not all(left != right for left, right in zip(items, items[1:]))]
    _need(bool(assignments), "no admissible seeded crossover assignment sequence")
    assignment_order = rng.choice(assignments)
    rows: list[dict[str, Any]] = []
    sequence = 0
    for block in range(1, BLOCKS + 1):
        swapped = assignment_order[block - 1]
        receiver_positions = {"A": "P2", "C": "P1"} if swapped else {"A": "P1", "C": "P2"}
        assignment_id = "A-P2_C-P1" if swapped else "A-P1_C-P2"
        conditions = list(CONDITIONS)
        rng.shuffle(conditions)
        for condition in conditions:
            receiver_order = list(RECEIVERS)
            rng.shuffle(receiver_order)
            for receiver in receiver_order:
                sequence += 1
                rows.append({
                    "sequence": sequence,
                    "block": block,
                    "position_assignment_id": assignment_id,
                    "receiver_alias": receiver,
                    "receiver_position": receiver_positions[receiver],
                    "condition": condition,
                    "capture_id": f"CX{sequence:02d}",
                    "row_mapping": "row 0..30 to code chip 0..30; row 31 guard",
                })
    return rows


def _validate_assignment_randomization(plan: dict[str, Any]) -> None:
    contract = plan.get("experiment_contract", {}).get("assignment_randomization")
    replication = plan.get("replication", {}).get("assignment_randomization")
    _need(contract == ASSIGNMENT_RANDOMIZATION and
          replication == ASSIGNMENT_RANDOMIZATION,
          "plan does not declare the frozen stratified assignment randomization")


def _canonical_geometry(value: Any) -> dict[str, Any]:
    root_fields = {"schema", "coordinate_datum", "bearing_convention", "height_datum",
                   "orientation_convention", "source", *POSITIONS}
    _need(isinstance(value, dict) and set(value) == root_fields and
          value.get("schema") == GEOMETRY_SCHEMA,
          "plan geometry differs from the versioned source and receiver-station contract")

    coordinate_fields = {"source_point", "receiver_point", "bearing_zero_mark"}
    datum = value["coordinate_datum"]
    _need(isinstance(datum, dict) and set(datum) == coordinate_fields,
          "coordinate datum must identify source/receiver points and bearing zero mark")
    normalized: dict[str, Any] = {
        "schema": GEOMETRY_SCHEMA,
        "coordinate_datum": {},
    }
    for field in coordinate_fields:
        text = datum[field]
        _need(isinstance(text, str) and bool(text.strip()),
              f"coordinate_datum.{field} must be a measurement reference")
        normalized["coordinate_datum"][field] = text.strip()

    for field in ("bearing_convention", "height_datum", "orientation_convention"):
        text = value[field]
        _need(isinstance(text, str) and bool(text.strip()),
              f"{field} must be an explicit shared measurement reference")
        normalized[field] = text.strip()

    source = value["source"]
    source_fields = {"height_cm", "orientation_deg", "cable_route",
                     "nearby_conductors", "placement_fixation"}
    _need(isinstance(source, dict) and set(source) == source_fields,
          "source setup fields differ from the versioned Board B contract")
    normalized_source: dict[str, Any] = {}
    for field in ("height_cm", "orientation_deg"):
        number = source[field]
        _need(isinstance(number, (int, float)) and not isinstance(number, bool) and
              math.isfinite(float(number)), f"source.{field} must be finite")
        normalized_source[field] = float(number)
    _need(normalized_source["height_cm"] >= 0 and
          0 <= normalized_source["orientation_deg"] < 360,
          "source setup is outside valid height/orientation bounds")
    for field in ("cable_route", "placement_fixation"):
        text = source[field]
        _need(isinstance(text, str) and bool(text.strip()),
              f"source.{field} must be an explicit record")
        normalized_source[field] = text.strip()
    conductors = source["nearby_conductors"]
    _need(isinstance(conductors, dict) and set(conductors) == {"status", "description"},
          "source.nearby_conductors must record status and description")
    status = conductors["status"]
    _need(status in ("OBSERVED", "NONE_OBSERVED"),
          "source.nearby_conductors.status is invalid")
    description = conductors["description"]
    _need(isinstance(description, str) and bool(description.strip()),
          "source.nearby_conductors.description is required")
    description = description.strip()
    _need(status != "NONE_OBSERVED" or "none observed" in description.casefold(),
          "source.nearby_conductors must explicitly say none observed")
    normalized_source["nearby_conductors"] = {"status": status, "description": description}
    normalized["source"] = normalized_source

    position_fields = {"distance_cm_from_B", "bearing_deg_from_B", "height_cm",
                       "orientation_deg", "distance_method", "cable_route",
                       "nearby_conductors", "placement_fixation"}
    for position in POSITIONS:
        item = value[position]
        _need(isinstance(item, dict) and set(item) == position_fields,
              f"{position} geometry fields differ from the versioned contract")
        normalized_item: dict[str, Any] = {}
        for field in ("distance_cm_from_B", "bearing_deg_from_B", "height_cm", "orientation_deg"):
            number = item[field]
            _need(isinstance(number, (int, float)) and not isinstance(number, bool) and
                  math.isfinite(float(number)), f"{position}.{field} must be finite")
            normalized_item[field] = float(number)
        _need(normalized_item["distance_cm_from_B"] > 0 and
              normalized_item["height_cm"] >= 0 and
              0 <= normalized_item["bearing_deg_from_B"] < 360 and
              0 <= normalized_item["orientation_deg"] < 360,
              f"{position} geometry is outside valid bounds")

        for field in ("distance_method", "cable_route", "placement_fixation"):
            text = item[field]
            _need(isinstance(text, str) and bool(text.strip()),
                  f"{position}.{field} must be an explicit record")
            normalized_item[field] = text.strip()

        conductors = item["nearby_conductors"]
        _need(isinstance(conductors, dict) and set(conductors) == {"status", "description"},
              f"{position}.nearby_conductors must record status and description")
        status = conductors["status"]
        _need(status in ("OBSERVED", "NONE_OBSERVED"),
              f"{position}.nearby_conductors.status is invalid")
        description = conductors["description"]
        _need(isinstance(description, str) and bool(description.strip()),
              f"{position}.nearby_conductors.description is required")
        description = description.strip()
        _need(status != "NONE_OBSERVED" or "none observed" in description.casefold(),
              f"{position}.nearby_conductors must explicitly say none observed")
        normalized_item["nearby_conductors"] = {
            "status": status, "description": description,
        }
        normalized[position] = normalized_item

    p1 = tuple(normalized["P1"][key] for key in
               ("distance_cm_from_B", "bearing_deg_from_B", "height_cm"))
    p2 = tuple(normalized["P2"][key] for key in
               ("distance_cm_from_B", "bearing_deg_from_B", "height_cm"))
    _need(p1 != p2, "P1/P2 must be distinct receiver stations")
    return normalized


def _validate_geometry_contract(plan: dict[str, Any]) -> dict[str, Any]:
    geometry = _canonical_geometry(plan.get("position_geometry"))
    geom_hash = _sha(json.dumps(geometry, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False).encode("utf-8"))
    _need(plan.get("position_geometry") == geometry and
          plan.get("position_geometry_sha256") == geom_hash,
          "frozen source/station geometry or hash differs")
    source_hash = _sha(json.dumps(geometry["source"], sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode("utf-8"))
    _need(plan.get("source_setup_sha256") == source_hash and
          plan.get("position_effect_scope") == POSITION_EFFECT_SCOPE,
          "Board B source setup hash or receiver-station effect scope differs")
    _need(plan.get("scientific_question") == SCIENTIFIC_QUESTION and
          plan.get("hypotheses") == SCIENTIFIC_HYPOTHESES,
          "frozen question and hypotheses must distinguish receiver identity from station bundle")
    _need(plan.get("source_location") == {
        "board_alias": "B",
        "movement": "fixed for every block and capture",
        "reference_origin": geometry["coordinate_datum"]["source_point"],
    }, "source location does not match the exact frozen coordinate datum")
    _need(plan.get("position_confirmation") == {
        "per_block_operator_confirmation_required": True,
        "confirmation_schema": POSITION_RECORD_SCHEMA,
        "exact_token_template": "CONFIRM-BLOCK-{block:02d}-A@{P1|P2}-C@{P1|P2}-RADIOS-OFF",
        "identity_bound_all_board_off_receipts_before_and_after": True,
        "position_receipt_persisted_before_first_block_capture": True,
    }, "position confirmation schema differs from the versioned plan contract")
    return geometry


def _validate_plan(plan: dict[str, Any], plan_path: Path) -> list[dict[str, Any]]:
    _need(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "input is not an immutable crossover plan")
    seed_text = plan.get("schedule_seed")
    _need(isinstance(seed_text, str) and len(seed_text) == 16 and
          all(char in "0123456789ABCDEF" for char in seed_text),
          "schedule seed must be 16 uppercase hexadecimal digits")
    schedule = _schedule(int(seed_text, 16))
    _need(plan.get("schedule") == schedule and len(schedule) == CAPTURES and
          sum(row["condition"] == "bounded-active" for row in schedule) == ACTIVE_EVENTS,
          "plan schedule differs from independent 48-bank reconstruction")
    _validate_assignment_randomization(plan)
    _validate_geometry_contract(plan)
    contract = plan.get("experiment_contract", {})
    score_contract = contract.get("score", {}) if isinstance(contract, dict) else {}
    _need(isinstance(contract, dict) and contract.get("schema") == PLAN_SCHEMA and
          contract.get("position_effect_scope") == POSITION_EFFECT_SCOPE and
          score_contract.get("position_effect_scope") == POSITION_EFFECT_SCOPE and
          score_contract.get("report_by_receiver_station_bundle_cell") is True,
          "experiment contract does not define the station-bundle position effect")
    analysis = plan.get("analysis", {})
    _need(analysis.get("threshold") == THRESHOLD and
          analysis.get("alignment_search") is False and
          analysis.get("polarity_search") == "absolute value only" and
          analysis.get("guard_row_31_included") is False and
          analysis.get("receiver_position_outcomes") ==
          "four separate A/C-by-P1/P2 station-bundle cells; no pooling" and
          analysis.get("position_effect_scope") == POSITION_EFFECT_SCOPE and
          analysis.get("endpoint_occupancy") ==
          "SIGNED9-RANGE-BOUNDARY-ONLY-DESCRIPTIVE; cannot change the fixed score gate",
          "plan changed the fixed zero-lag 0.80 score contract")
    resource = plan.get("resource_limits", {})
    _need(resource.get("max_bounded_active_events") == ACTIVE_EVENTS and
          resource.get("commanded_duration_per_event_ms") == ACTIVE_DURATION_MS and
          resource.get("maximum_commanded_duration_ms") == MAX_DURATION_MS,
          "plan resource cap differs from 16 events / 49,600 ms")
    source = plan.get("source_profile", {})
    _need(source.get("firmware") == "sdr8266-tx-fixed-2412" and
          source.get("version") == "0.1.21" and source.get("center_mhz") == 2412 and
          source.get("code_bits") == CODE_BITS and source.get("symbols") == SCORED_ROWS and
          source.get("total_ms") == ACTIVE_DURATION_MS,
          "plan source profile differs from fixed TX 0.1.21 long-code profile")
    receiver = plan.get("receiver_profile", {})
    _need(receiver.get("version") == "BANK32-0.1.2" and receiver.get("cpu_mhz") == 80 and
          receiver.get("baud") == 115200 and receiver.get("rows") == ROWS and
          receiver.get("samples_per_row") == SAMPLES and
          receiver.get("row_31_role") == "guard only; excluded from score" and
          receiver.get("first_row_us") == ROW_ZERO_US and
          receiver.get("row_period_us") == ROW_PERIOD_US,
          "plan receiver profile differs from the fixed BANK32 acquisition/scoring profile")

    identities = plan.get("usb_identity_sha256_by_alias", {})
    boards = plan.get("boards", {})
    _need(set(identities) == set("ABC") and len(set(identities.values())) == 3 and
          set(boards) == set("ABC"), "plan must bind three unique ESP8266 identities")
    for alias in "ABC":
        identity = identities[alias]
        _need(isinstance(identity, str) and len(identity) == 64 and
              all(c in "0123456789ABCDEF" for c in identity),
              f"Board {alias} identity is not uppercase SHA-256")
        _need(boards[alias].get("usb_identity_sha256") == identity,
              f"Board {alias} board receipt identity differs")

    implementation = plan.get("implementation_file_sha256_normalized_lf")
    _need(isinstance(implementation, dict) and set(implementation) == EXPECTED_IMPLEMENTATION,
          "source closure differs from the independently fixed plan/runner/analyzer/verifier dependency set")
    for relative, digest in implementation.items():
        path = _path_inside(ROOT, relative, "implementation source")
        _need(path.is_file(), f"implementation source missing: {relative}")
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
        _need(_sha(text.encode("utf-8")) == digest,
              f"implementation source hash mismatch: {relative}")

    artifacts = plan.get("artifacts", {})
    _need(set(artifacts) == {"receiver_target", "source_target", "restore_A", "restore_B", "restore_C"},
          "plan does not bind exact target and A/B/C restoration artifacts")
    for name, artifact in artifacts.items():
        image = _path_inside(ROOT, artifact.get("image_file"), f"{name} image")
        receipt = _path_inside(ROOT, artifact.get("receipt_file"), f"{name} build receipt")
        _need(image.is_file() and image.stat().st_size == artifact.get("image_bytes") and
              _sha_file(image) == artifact.get("image_sha256"),
              f"{name} image bytes/hash changed")
        _need(receipt.is_file() and _sha_file(receipt) == artifact.get("receipt_sha256"),
              f"{name} build receipt hash changed")
    _need(source.get("image_sha256") == artifacts["source_target"].get("image_sha256"),
          "source profile image hash differs from the exact frozen TX artifact")

    preflight = plan.get("preflight", {})
    collection_ref = preflight.get("collection", {})
    collection_path = _path_inside(ROOT, collection_ref.get("file"), "preflight collection")
    _need(collection_path.is_file() and _sha_file(collection_path) == collection_ref.get("sha256"),
          "frozen A/B/C identity/off preflight changed")
    collection = _json(collection_path, "preflight collection")
    _need(collection.get("result") == "PASS" and
          collection.get("all_devices_radio_off_verified") is True and
          collection.get("usb_identity_sha256_by_alias") == identities,
          "frozen preflight does not report exact A/B/C radio-off identities")
    for alias in "ABC":
        receipt_name = collection.get("receipts", {}).get(alias)
        receipt_path = _path_inside(collection_path.parent, receipt_name,
                                    f"Board {alias} preflight receipt")
        binding = preflight.get("board_receipts", {}).get(alias, {})
        _need(receipt_path.is_file() and _sha_file(receipt_path) == binding.get("sha256"),
              f"Board {alias} preflight receipt hash differs")
        board = _json(receipt_path, f"Board {alias} preflight receipt")
        profiles = {
            "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
            "B": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200),
            "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
        }
        firmware, version, cpu_mhz, baud = profiles[alias]
        info = board.get("firmware", {})
        serial = board.get("host_serial", {})
        _need(board.get("radio_off_verified") is True and board.get("capture_started") is False and
              board.get("rf_stimulus_used") is False and
              board.get("usb_identity_sha256") == identities[alias] and
              board.get("device_alias") == f"Board {alias}" and
              info.get("firmware") == firmware and info.get("version") == version and
              info.get("chip") == "ESP8266EX" and info.get("cpu_mhz") == cpu_mhz and
              info.get("channel") == 0 and info.get("radio") == "off" and
              serial.get("baud") == baud,
              f"Board {alias} preflight does not prove identity-matched radio-off")
        _need(collection.get("selected_ports", {}).get(alias) == plan["ports"].get(alias),
              f"Board {alias} preflight port locator differs from the plan")
        board_binding = preflight.get("board_receipts", {}).get(alias, {})
        _need(board_binding.get("file") == receipt_path.relative_to(ROOT.resolve()).as_posix(),
              f"Board {alias} preflight receipt path differs from the plan binding")
    outputs = plan.get("outputs", {})
    _need(plan_path.resolve().relative_to(ROOT.resolve()).as_posix() ==
          outputs.get("preregistration"), "plan path differs from frozen output binding")
    expected_run = (plan_path.parent / "run.json").resolve()
    _need(outputs.get("run") == expected_run.relative_to(ROOT.resolve()).as_posix() and
          outputs.get("preregistration") == plan_path.resolve().relative_to(ROOT.resolve()).as_posix(),
          "frozen run output path differs from plan directory")
    return schedule


def _manifest(record: dict[str, Any], key: str, field: str, path: Path) -> str:
    artifacts = record.get("artifacts", {})
    item = artifacts.get(key, {})
    data = path.read_bytes()
    digest = _sha(data)
    _need(record.get(field) == path.name and item.get("file") == path.name and
          item.get("bytes") == len(data) and item.get("sha256") == digest,
          f"run manifest for {key} differs from archived bytes")
    return digest


def _signed10(value: int) -> int:
    lane = value & 0x3FF
    return lane - 0x400 if lane & 0x200 else lane


def _decode_q(payload: bytes) -> list[float]:
    _need(len(payload) == PAYLOAD_BYTES, f"RAW32 payload must be exactly {PAYLOAD_BYTES} bytes")
    result: list[float] = []
    for row in range(ROWS):
        sum_squares = 0
        offset = row * SAMPLES * 4
        for sample in range(SAMPLES):
            word = struct.unpack_from("<I", payload, offset + sample * 4)[0]
            i_value = _signed10(word)
            q_value = _signed10(word >> 10)
            sum_squares += i_value * i_value + q_value * q_value
        result.append(math.sqrt(sum_squares / SAMPLES) / 512.0)
    return result


def _correlation(q_rows: list[float]) -> tuple[float | None, float | None]:
    _need(len(q_rows) == ROWS and all(math.isfinite(float(x)) for x in q_rows[:SCORED_ROWS]),
          "independent correlation input requires 32 finite rows")
    try:
        signed = statistics.correlation(q_rows[:SCORED_ROWS], [int(x) for x in CODE_BITS])
    except statistics.StatisticsError:
        signed = None
    return signed, None if signed is None else abs(signed)


def _metadata(metadata: bytes, receipt: dict[str, Any], capture_id: str) -> list[dict[str, int]]:
    _need(len(metadata) == METADATA_BYTES, f"{capture_id} metadata must be {METADATA_BYTES} bytes")
    result: list[dict[str, int]] = []
    prior_start = -1
    for row in range(ROWS):
        start_us, end_us, cycles, status, changed = struct.unpack_from("<IIIII", metadata, row * 20)
        expected = ROW_ZERO_US + row * ROW_PERIOD_US
        lateness = start_us - expected
        _need(start_us > prior_start and 0 <= lateness <= MAX_LATENESS_US and
              start_us <= end_us and end_us - start_us < ROW_PERIOD_US and cycles > 0 and
              status == ROW_STATUS_OK and changed == SAMPLES,
              f"{capture_id} metadata row {row} violates count/status/timing limits")
        result.append({"row": row, "start_us": start_us, "expected_start_us": expected,
                       "lateness_us": lateness, "elapsed_cycles": cycles,
                       "status_word": status, "changed": changed, "capture_end_us": end_us})
        prior_start = start_us
    _need(receipt.get("rows") == result, f"{capture_id} bank row summaries differ from metadata bytes")
    return result


def _verify_bank(payload: bytes, metadata: bytes, receipt_bytes: bytes,
                 capture_id: str) -> dict[str, Any]:
    receipt = json.loads(receipt_bytes.decode("utf-8"), object_pairs_hook=_unique_object,
                         parse_constant=_bad_constant)
    _need(isinstance(receipt, dict) and receipt.get("schema") == BANK_SCHEMA and
          receipt.get("result") == "PASS" and receipt.get("error") is None and
          receipt.get("go_attempted") is True and receipt.get("radio_off_verified") is True,
          f"{capture_id} bank receipt does not report a completed safe-off bank")
    _need("not a shared RF or sample clock" in str(receipt.get("host_timing_scope", "")) and
          "CPU scheduling" in str(receipt.get("device_timing_scope", "")),
          f"{capture_id} timing scope overstates host/device clocks")
    files = receipt.get("files", {})
    names = {key: str(files.get(key, "")).replace("\\", "/").rsplit("/", 1)[-1]
             for key in ("payload", "metadata", "receipt")}
    sequence = int(capture_id[2:])
    _need(names == {"payload": f"bank-{sequence:02d}.raw32",
                    "metadata": f"bank-{sequence:02d}.metadata.bin",
                    "receipt": f"bank-{sequence:02d}.bank.json"},
          f"{capture_id} bank receipt file names differ from schedule identity")
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    metadata_crc = zlib.crc32(metadata) & 0xFFFFFFFF
    payload_sha = _sha(payload)
    metadata_sha = _sha(metadata)
    _need(receipt.get("payload_sha256") == payload_sha and
          receipt.get("metadata_sha256") == metadata_sha and
          receipt.get("payload_crc32_host") == f"{payload_crc:08X}" and
          receipt.get("metadata_crc32_host") == f"{metadata_crc:08X}",
          f"{capture_id} RAW32 bytes fail sidecar hash/CRC")
    profile = receipt.get("bank_profile", {})
    fixed_profile = {
        "version": "BANK32-0.1.2", "time_sync": True, "longcode_profile": True,
        "rows": ROWS, "samples_per_row": SAMPLES, "metadata_bytes": METADATA_BYTES,
        "payload_bytes": PAYLOAD_BYTES, "first_us": ROW_ZERO_US,
        "period_us": ROW_PERIOD_US, "max_row_lateness_us": MAX_LATENESS_US,
    }
    for key, value in fixed_profile.items():
        _need(profile.get(key) == value, f"{capture_id} bank profile {key} differs")
    for name in ("initial_info", "final_info"):
        info = receipt.get(name, {})
        _need(info.get("chip") == "ESP8266EX" and info.get("radio") == "off",
              f"{capture_id} {name} does not report ESP8266 radio-off")
    ready, start, data, end = (receipt.get(key, {}) for key in ("ready", "start", "data", "end"))
    first_sequence = ready.get("first_seq")
    _need(isinstance(first_sequence, int) and not isinstance(first_sequence, bool) and
          1 <= first_sequence <= 0xFFFFFFFF and ready.get("rows") == ROWS and
          ready.get("samples") == SAMPLES and start.get("first_seq") == first_sequence and
          start.get("rows") == ROWS and start.get("samples") == SAMPLES and
          start.get("first_us") == ROW_ZERO_US and start.get("period_us") == ROW_PERIOD_US,
          f"{capture_id} READY/START sequence or count differs")
    _need(data.get("first_seq") == first_sequence and data.get("rows") == ROWS and
          data.get("samples") == SAMPLES and data.get("metadata_bytes") == METADATA_BYTES and
          data.get("payload_bytes") == PAYLOAD_BYTES and
          data.get("metadata_crc32") == f"{metadata_crc:08X}" and
          data.get("payload_crc32") == f"{payload_crc:08X}",
          f"{capture_id} DATA record differs from raw bytes")
    _need(end.get("rows") == ROWS and end.get("changed") == ROWS * SAMPLES and
          end.get("outside") == 0 and end.get("guard") == 0 and end.get("radio_off") == 1 and
          end.get("missed_deadlines") == 0 and end.get("lease_ok") == 1,
          f"{capture_id} firmware END gates fail")
    gate_keys = ("metadata_crc32", "payload_crc32", "row_count", "row_status", "changed_count",
                 "prefill_marker", "schedule_lateness", "firmware_end_gates")
    integrity = receipt.get("integrity", {})
    _need(all(integrity.get(key) == "PASS" for key in gate_keys),
          f"{capture_id} integrity receipt does not pass every bank gate")
    rows = _metadata(metadata, receipt, capture_id)
    for row in range(ROWS):
        seq = (first_sequence + row) & 0xFFFFFFFF
        seq = seq or 1
        marker = (PREFILL << 20) | (0x00050000 ^ ((seq & 0xFFF) << 4))
        for sample in range(SAMPLES):
            word = struct.unpack_from("<I", payload, (row * SAMPLES + sample) * 4)[0]
            _need(word != (marker ^ sample), f"{capture_id} row {row} contains prefill")
    return {"payload_sha256": payload_sha, "metadata_sha256": metadata_sha,
            "bank_receipt_sha256": _sha(receipt_bytes), "metadata_rows": rows,
            "row_q_values": _decode_q(payload)}


def _close(observed: Any, expected: float | None, label: str) -> None:
    if expected is None:
        _need(observed is None, f"{label} should be null for a constant vector")
        return
    _need(isinstance(observed, (int, float)) and not isinstance(observed, bool) and
          math.isfinite(float(observed)) and
          math.isclose(float(observed), expected, rel_tol=TOLERANCE, abs_tol=TOLERANCE),
          f"{label} differs from independent calculation")


def _confirmations(plan: dict[str, Any], run: dict[str, Any], plan_hash: str,
                   run_dir: Path) -> dict[int, str]:
    result: dict[int, str] = {}
    records = run.get("position_confirmations", [])
    _need(isinstance(records, list), "run position confirmation index is not a list")
    for record in records:
        _need(isinstance(record, dict), "run position confirmation reference malformed")
        block = record.get("block")
        _need(isinstance(block, int) and not isinstance(block, bool) and 1 <= block <= BLOCKS,
              "position confirmation block outside 1..8")
        _need(block not in result, f"duplicate position confirmation for block {block}")
        path = _path_inside(ROOT, record.get("file"), f"block {block} confirmation")
        _need(path.is_file() and _sha_file(path) == record.get("sha256"),
              f"block {block} position confirmation hash differs")
        confirm = _json(path, "position confirmation")
        block_rows = [item for item in plan["schedule"] if item["block"] == block]
        assignment_id = block_rows[0]["position_assignment_id"]
        positions = {item["receiver_alias"]: item["receiver_position"] for item in block_rows}
        token = (f"CONFIRM-BLOCK-{block:02d}-A@{positions['A']}-C@{positions['C']}-RADIOS-OFF")
        expected_path = plan["outputs"]["position_confirmations"][str(block)]
        _need(record.get("file") == expected_path and
              confirm.get("schema") == POSITION_SCHEMA and confirm.get("result") == "PASS" and
              confirm.get("plan_sha256") == plan_hash and confirm.get("block") == block and
              confirm.get("position_assignment_id") == assignment_id and
              confirm.get("receiver_positions") == positions and
              confirm.get("operator_typed_confirmation") == token and
              confirm.get("position_geometry_sha256") == plan["position_geometry_sha256"] and
              confirm.get("position_geometry") == plan["position_geometry"] and
              confirm.get("persisted_before_first_capture") is True and
              confirm.get("capture_count_at_persist") == (block - 1) * 6,
              f"block {block} confirmation does not match the exact plan and preceding captures")
        refs = confirm.get("off_probe_receipts")
        _need(isinstance(refs, list) and len(refs) == 2 and refs == record.get("off_probe_receipts"),
              f"block {block} confirmation does not bind before/after OFF probes")
        for phase, ref in zip(("before", "after"), refs):
            off_path = _path_inside(ROOT, ref.get("file"), f"block {block} {phase} OFF probe")
            _need(off_path.is_file() and _sha_file(off_path) == ref.get("sha256") and
                  ref.get("file") == plan["outputs"]["off_probe_receipts"][f"{block}:{phase}"],
                  f"block {block} {phase} OFF probe bytes/path differ")
            off = _json(off_path, "radio-off probe")
            identities = plan["usb_identity_sha256_by_alias"]
            _need(off.get("schema") == OFF_PROBE_SCHEMA and off.get("result") == "PASS" and
                  off.get("all_three_radio_off") is True and off.get("block") == block and
                  off.get("phase") == phase and off.get("identity_check") == "PASS" and
                  off.get("post_ports_and_identity", {}).get("identity_check") == "PASS" and
                  off.get("usb_identity_sha256_by_alias") == identities and
                  set(off.get("safe_off", {})) == set("ABC") and all(
                      off["safe_off"][a].get("result") == "PASS" and
                      off["safe_off"][a].get("radio_off_verified") is True for a in "ABC"),
                  f"block {block} {phase} OFF probe does not verify identity-bound A/B/C radio-off")
        result[block] = record["sha256"]
    blocks = sorted(result)
    _need(blocks == list(range(1, len(blocks) + 1)),
          "position confirmations are not a sequential block prefix")
    bank_rows = run.get("banks", [])
    _need(isinstance(bank_rows, list), "run bank index is not a list")
    max_confirmed = min(BLOCKS, len(bank_rows) // 6 + 1)
    _need(len(blocks) <= max_confirmed,
          "position confirmation is ahead of the next sequential block")
    return result


def _preinstall_off(plan: dict[str, Any], run: dict[str, Any]) -> None:
    reference = run.get("initial_identity_bound_radio_off")
    _need(isinstance(reference, dict) and
          reference.get("file") == plan["outputs"].get("preinstall_radio_off"),
          "run has no plan-bound pre-install radio-off receipt")
    path = _path_inside(ROOT, reference.get("file"), "pre-install radio-off receipt")
    _need(path.is_file() and _sha_file(path) == reference.get("sha256"),
          "pre-install radio-off receipt hash differs")
    probe = _json(path, "pre-install identity/off probe")
    _need(probe.get("schema") == OFF_PROBE_SCHEMA and probe.get("result") == "PASS" and
          probe.get("block") is None and probe.get("phase") == "pre-install" and
          probe.get("all_three_radio_off") is True and
          probe.get("identity_check") == "PASS" and
          probe.get("post_ports_and_identity", {}).get("identity_check") == "PASS" and
          probe.get("usb_identity_sha256_by_alias") == plan["usb_identity_sha256_by_alias"] and
          set(probe.get("safe_off", {})) == set("ABC") and all(
              probe["safe_off"][a].get("result") == "PASS" and
              probe["safe_off"][a].get("radio_off_verified") is True for a in "ABC"),
          "pre-install live A/B/C identity/off probe is invalid")


def _campaign_score(scores: dict[str, float | None], schedule: list[dict[str, Any]],
                    complete: bool) -> str:
    if not complete:
        return "INCONCLUSIVE"
    for receiver in RECEIVERS:
        for position in POSITIONS:
            rows = [row for row in schedule if row["receiver_alias"] == receiver and
                    row["receiver_position"] == position]
            active = [scores[row["capture_id"]] for row in rows
                      if row["condition"] == "bounded-active"]
            controls = [scores[row["capture_id"]] for row in rows
                        if row["condition"] in {"source-off", "arm-only"}]
            if (len(active) != 4 or not all(value is not None and value >= THRESHOLD
                                            for value in active) or
                    len(controls) != 8 or not all(value is not None and value < THRESHOLD
                                                  for value in controls)):
                return "FAIL"
    return "PASS"


def verify(plan_path: Path, run_path: Path, analysis_path: Path) -> dict[str, Any]:
    plan_path = plan_path.resolve()
    run_path = run_path.resolve()
    analysis_path = analysis_path.resolve()
    _need(plan_path.is_relative_to(ROOT.resolve()) and run_path.is_relative_to(ROOT.resolve()) and
          analysis_path.is_relative_to(ROOT.resolve()), "all verifier inputs must remain in repository")
    plan = _json(plan_path, "crossover plan")
    schedule = _validate_plan(plan, plan_path)
    plan_hash = _sha_file(plan_path)
    run = _json(run_path, "crossover run receipt")
    analysis = _json(analysis_path, "production analysis")
    _need(run.get("schema") == RUN_SCHEMA and run.get("preregistration_sha256") == plan_hash and
          run.get("schedule") == schedule and run.get("schedule_seed") == plan["schedule_seed"] and
          run.get("position_geometry_sha256") == plan["position_geometry_sha256"] and
          run.get("source_setup_sha256") == plan["source_setup_sha256"] and
          run.get("position_effect_scope") == POSITION_EFFECT_SCOPE and
          run.get("station_outcomes_are_pure_translation") is False and
          run_path.relative_to(plan_path.parent).as_posix() == "run.json" and
          analysis_path.relative_to(plan_path.parent).as_posix() == "analysis.json",
          "run receipt does not bind independent plan schedule")
    _need(analysis.get("schema") == ANALYSIS_SCHEMA and
          analysis.get("preregistration_sha256") == plan_hash and
          analysis.get("run_sha256") == _sha_file(run_path) and
          analysis.get("position_geometry_sha256") == plan["position_geometry_sha256"] and
          analysis.get("source_setup_sha256") == plan["source_setup_sha256"] and
          analysis.get("position_effect_scope") == POSITION_EFFECT_SCOPE and
          analysis.get("station_outcomes_are_pure_translation") is False,
          "production analysis does not bind exact plan and run bytes")
    confirmations = _confirmations(plan, run, plan_hash, run_path.parent)
    _preinstall_off(plan, run)
    run_rows = run.get("banks", [])
    _need(isinstance(run_rows, list) and len(run_rows) <= CAPTURES,
          "run rows exceed the 48-capture schedule")
    _need(schedule[:len(run_rows)] == [{key: item.get(key) for key in schedule[0]}
                                      for item in run_rows],
          "run rows are not a sequential prefix of the frozen schedule")
    production_rows = analysis.get("per_capture", [])
    _need(isinstance(production_rows, list) and len(production_rows) == CAPTURES,
          "production analysis must contain one row per frozen schedule slot")
    scores: dict[str, float | None] = {}
    capture_refs: list[dict[str, Any]] = []
    errors: list[str] = []
    for index, expected in enumerate(schedule):
        production = production_rows[index]
        _need(isinstance(production, dict), f"analysis row {index + 1} malformed")
        for key in ("sequence", "block", "position_assignment_id", "receiver_alias",
                    "receiver_position", "condition", "capture_id"):
            _need(production.get(key) == expected.get(key),
                  f"analysis row {index + 1} {key} differs from frozen schedule")
        if index >= len(run_rows):
            _need(production.get("result") == "NOT-RUN",
                  f"unrun capture {expected['capture_id']} is misclassified")
            scores[expected["capture_id"]] = None
            capture_refs.append({"capture_id": expected["capture_id"], "result": "NOT-RUN"})
            continue
        record = run_rows[index]
        block = expected["block"]
        _need(block in confirmations and
              record.get("position_confirmation_sha256") == confirmations[block],
              f"capture {expected['capture_id']} is not bound to its persisted block confirmation")
        _need(record.get("position_confirmation_file") == plan["outputs"][
            "position_confirmations"][str(block)],
            f"capture {expected['capture_id']} position confirmation path differs")
        run_dir = run_path.parent
        payload_path = _direct_file(run_dir, record.get("payload_file"), "RAW32 payload")
        metadata_path = _direct_file(run_dir, record.get("metadata_file"), "RAW32 metadata")
        bank_path = _direct_file(run_dir, record.get("bank_receipt_file"), "bank receipt")
        source_path = _direct_file(run_dir, record.get("source_state_file"), "source state")
        payload = payload_path.read_bytes()
        metadata = metadata_path.read_bytes()
        bank_bytes = bank_path.read_bytes()
        source_state = _json(source_path, "source state")
        for key in ("capture_id", "sequence", "block", "receiver_alias", "condition",
                    "receiver_position", "position_assignment_id"):
            _need(source_state.get(key) == expected.get(key),
                  f"{expected['capture_id']} source-state {key} differs from schedule")
        _need(source_state.get("position_confirmation_sha256") == confirmations[block],
              f"{expected['capture_id']} source-state confirmation binding differs")
        hashes = {
            "payload": _manifest(record, "payload", "payload_file", payload_path),
            "metadata": _manifest(record, "metadata", "metadata_file", metadata_path),
            "bank_receipt": _manifest(record, "bank_receipt", "bank_receipt_file", bank_path),
            "source_state": _manifest(record, "source_state", "source_state_file", source_path),
        }
        independent = _verify_bank(payload, metadata, bank_bytes, expected["capture_id"])
        signed, absolute = _correlation(independent["row_q_values"])
        score = absolute
        scores[expected["capture_id"]] = score
        above = score is not None and score >= THRESHOLD
        gate = "NOT-SCORED" if score is None else (
            "ABOVE-THRESHOLD" if above else "AT-OR-BELOW-THRESHOLD")
        _close(production.get("signed_correlation"), signed,
               f"production {expected['capture_id']} signed correlation")
        _close(production.get("absolute_correlation"), absolute,
               f"production {expected['capture_id']} absolute correlation")
        metric = production.get("metric")
        _need(isinstance(metric, dict), f"production metric missing for {expected['capture_id']}")
        _close(metric.get("signed_correlation"), signed,
               f"production metric {expected['capture_id']} signed correlation")
        _close(metric.get("absolute_correlation"), absolute,
               f"production metric {expected['capture_id']} absolute correlation")
        _need(production.get("acquisition_integrity") == "PASS" and
              production.get("above_fixed_threshold") is above and
              metric.get("threshold") == THRESHOLD and metric.get("score_gate") == gate and
              metric.get("code_bits") == CODE_BITS and metric.get("guard_row") == 31 and
              metric.get("guard_row_used") is False and
              metric.get("row_mapping") == "rows 0..30 map directly to chips 0..30; no alignment search" and
              production.get("payload_sha256") == hashes["payload"] and
              production.get("metadata_sha256") == hashes["metadata"] and
              production.get("bank_receipt_sha256") == hashes["bank_receipt"] and
              production.get("source_state_sha256") == hashes["source_state"],
              f"production score/classification/hash differs for {expected['capture_id']}")
        capture_refs.append({
            "capture_id": expected["capture_id"],
            "receiver_alias": expected["receiver_alias"],
            "receiver_position": expected["receiver_position"],
            "condition": expected["condition"],
            "payload_sha256": hashes["payload"],
            "metadata_sha256": hashes["metadata"],
            "bank_receipt_sha256": hashes["bank_receipt"],
            "signed_correlation": signed,
            "absolute_correlation": absolute,
            "above_fixed_threshold": above,
        })
    raw_complete = len(run_rows) == CAPTURES and all(
        row.get("acquisition_integrity") == "PASS" for row in production_rows)
    source_and_position_complete = (
        analysis.get("preinstall_identity_off_gate") == "PASS" and
        analysis.get("source_event_eligibility") == "PASS" and
        analysis.get("runner_execution_gate") == "PASS" and
        analysis.get("position_confirmation_gate") == "PASS" and
        analysis.get("resource_gate") == "PASS")
    complete_gate = raw_complete and source_and_position_complete
    replayed_score_gate = _campaign_score(scores, schedule, complete_gate)
    _need(analysis.get("scientific_score_gate") == replayed_score_gate,
          "production scientific score gate differs from independently replayed fixed scores")
    # Deliberately do not read/compare analysis.position_occupancy_descriptive_only:
    # those descriptive endpoint counts cannot affect the scientific score gate.
    return {
        "schema": SCHEMA,
        "result": "PASS" if not errors else "FAIL",
        "claim_class": "DERIVED-INDEPENDENT-RAW32-REPLAY",
        "position_geometry_sha256": plan["position_geometry_sha256"],
        "source_setup_sha256": plan["source_setup_sha256"],
        "position_effect_scope": POSITION_EFFECT_SCOPE,
        "station_outcomes_are_pure_translation": False,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "verification_scope": (
            "plan/schedule and confirmation bindings; independent RAW32/metadata hashes, CRC, "
            "fixed signed-10 q decode, absolute correlation, threshold classifications, score gate, "
            "and bound source/station setup semantics"),
        "not_revalidated_by_this_verifier": [
            "physical source ARM/START commands and acknowledgments",
            "source-off versus emission attribution",
            "live hardware identity and position as human-actuated",
            "exact A/B/C flash restoration and post-run radio-off",
            "absolute RF power, RF edge timing, RF frequency, or sample-rate calibration",
        ],
        "campaign_gate_relationship": (
            "Replay agreement is independent score evidence; it does not change the fixed score threshold, "
            "production source-event gate, restoration gate, or campaign disposition."),
        "plan_sha256": plan_hash,
        "run_sha256": _sha_file(run_path),
        "analysis_sha256": _sha_file(analysis_path),
        "captures_replayed": len(run_rows),
        "captures_missing_or_unrun": CAPTURES - len(run_rows),
        "scientific_score_gate_replayed": replayed_score_gate,
        "threshold": THRESHOLD,
        "score_tolerance": TOLERANCE,
        "verifier_source_sha256": _sha_file(Path(__file__).resolve()),
        "capture_references": capture_refs,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = verify(args.plan, args.run, args.analysis)
    except (VerificationError, OSError, ValueError, TypeError, KeyError) as exc:
        report = {"schema": SCHEMA, "result": "FAIL", "errors": [
            {"type": type(exc).__name__, "message": str(exc)}]}
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
