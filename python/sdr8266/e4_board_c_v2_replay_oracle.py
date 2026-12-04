"""Independent offline replay for the Board C v2 E4 capture contract.

The oracle consumes only caller-supplied bytes. It does not import or call the
Board C finalizer, open files, touch serial ports, draw a random seed, or emit
RF. Its PASS means that the supplied evidence is internally consistent and
the preregistered analyses were recomputed; it does not authenticate physical
origin or establish calibrated RF/sample-clock quantities.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import struct
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Mapping


PLAN_SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-executable"
CAPTURE_SCHEMA = "sdr8266-e4-board-c-v2-capture-incomplete-v1"
SESSION_SCHEMA = "sdr8266-e4-board-c-v2-session-v1"
DEVICE_STATE_SCHEMA = "sdr8266-e4-board-c-v2-device-state-v1"
SIDECAR_SCHEMA = "sdr8266-e4-board-c-v2-capture-sidecar-v1"
SOURCE_STATE_SCHEMA = "sdr8266-e4-board-c-v2-row-source-state-v1"
BINDING_SCHEMA = "sdr8266-e4-board-c-v2-capture-binding-v1"
ORACLE_SCHEMA = "sdr8266-e4-board-c-v2-independent-replay-v1"

FRAMES = {0: "55d301a5f5", 1: "55d3023c0c", 2: "55d3039646"}
ROLES = {"Board A": "idle", "Board B": "source", "Board C": "receiver"}
STATIONS = {"Board A": "left", "Board B": "middle", "Board C": "right"}
RECEIVER_OPTIONS = {"aperture": 0.6, "minimumScore": 0.65, "clockRange": 0.03, "clockSteps": 61}
TEMPLATE_SCHEMA = "sdr8266-e4-prospective-reference-templates-v1"
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")
_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$")
_START_RE = re.compile(r"^TX\s+START\b", re.IGNORECASE)
_PINNED_PROFILES = {
    "Board A": {
        "role": "idle",
        "original": ("sdr8266-rawburst", "0.1.3", 80, 115200, "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde"),
        "session": ("sdr8266-rawburst", "0.1.3", 80, 115200, "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde"),
    },
    "Board B": {
        "role": "source",
        "original": ("sdr8266-tx-fixed-2412", "0.1.18", 80, 115200, "b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c"),
        "session": ("sdr8266-tx-fixed-2412", "0.1.16", 80, 115200, "5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34"),
    },
    "Board C": {
        "role": "receiver",
        "original": ("sdr8266-rawburst", "0.1.5", 160, 460800, "85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf"),
        "session": ("sdr8266-rx-iqest", "0.1.10", 80, 115200, "981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359"),
    },
}


class E4BoardCV2ReplayOracleError(ValueError):
    """Raised when supplied evidence cannot be independently replayed."""


def _fail(message: str) -> None:
    raise E4BoardCV2ReplayOracleError(message)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.replace(b"\r\n", b"\n"))


def _compact_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _sha256(encoded)


def _compact_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    _fail(f"non-finite JSON number is not permitted: {value}")


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        _fail(f"non-finite JSON number is not permitted: {value}")
    return parsed


def _json_object(data: bytes, label: str) -> dict[str, Any]:
    if type(data) is not bytes:
        _fail(f"{label} must be supplied as bytes")
    try:
        value = json.loads(
            data.decode("utf-8", errors="strict"),
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_constant,
            parse_float=_finite_float,
        )
    except E4BoardCV2ReplayOracleError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise E4BoardCV2ReplayOracleError(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        _fail(f"{label} root must be an object")
    return value


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _same(actual: Any, expected: Any, label: str) -> None:
    if type(actual) is not type(expected) or actual != expected:
        _fail(f"{label} differs from the frozen contract")


def _sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or _SHA_RE.fullmatch(value) is None:
        _fail(f"{label} must be a lower-case 64-digit SHA-256")
    return value


def _utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or _UTC_RE.fullmatch(value) is None:
        _fail(f"{label} must be canonical UTC ISO-8601 ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise E4BoardCV2ReplayOracleError(f"{label} is not a valid UTC timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        _fail(f"{label} must be UTC")
    return parsed


def _safe_path(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        _fail(f"{label} must be a relative POSIX evidence path")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts) or path.as_posix() != value:
        _fail(f"{label} must be normalized and remain inside the evidence root")
    return value


def _validate_plan(plan_bytes: bytes) -> tuple[dict[str, Any], str, str]:
    plan = _json_object(plan_bytes, "executable plan")
    plan_hash = _sha256(plan_bytes)
    if plan.get("schema") != PLAN_SCHEMA or plan.get("draft_status") != "FROZEN_EXECUTABLE" \
            or plan.get("claim_class") != "FROZEN_EXECUTABLE_PLAN":
        _fail("plan is not an explicitly frozen executable Board C v2 artifact")
    enforcement = plan.get("draft_enforcement")
    if not isinstance(enforcement, dict) or enforcement.get("physical_execution_permitted_from_this_artifact") is not True:
        _fail("plan lacks its frozen execution-permitted marker")
    provenance = plan.get("execution_seed_provenance")
    if not isinstance(provenance, dict) or provenance.get("status") != "HOST_CSPRNG_SEED_RECORDED" \
            or not _is_int(plan.get("seed")) or not (1 <= plan["seed"] <= 0xFFFFFFFF) \
            or provenance.get("accepted_seed") != plan["seed"]:
        _fail("plan has internally inconsistent recorded-seed claims")
    frozen = plan.get("frozen_inputs")
    if not isinstance(frozen, dict):
        _fail("plan lacks frozen input identities")
    for name in ("method_sha256", "generator_sha256", "template_sha256", "schedule_sha256"):
        _sha(frozen.get(name), f"plan frozen_inputs.{name}")

    roles = plan.get("roles")
    if roles != {
        "receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A",
        "station_by_board": STATIONS,
    }:
        _fail("plan role map must be exactly A idle / B source / C right receiver")
    profiles = plan.get("role_profiles")
    if not isinstance(profiles, dict) or set(profiles) != set(ROLES):
        _fail("plan role_profiles must identify Board A, Board B and Board C")
    for alias, role in ROLES.items():
        if not isinstance(profiles[alias], dict) or profiles[alias].get("role") != role:
            _fail(f"plan {alias} role profile does not match its physical station")
        for phase in ("original", "session"):
            profile = profiles[alias].get(phase)
            firmware, version, cpu, baud, image = _PINNED_PROFILES[alias][phase]
            if not isinstance(profile, dict):
                _fail(f"plan {alias}.{phase} firmware profile is missing")
            expected_profile = {
                "firmware": firmware, "version": version, "cpu_mhz": cpu,
                "serial_baud": baud, "app_image_sha256": image,
            }
            for field, wanted in expected_profile.items():
                _same(profile.get(field), wanted, f"plan.{alias}.{phase}.{field}")

    fixed = plan.get("fixed_protocol")
    if not isinstance(fixed, dict):
        _fail("plan fixed_protocol is missing")
    if fixed.get("frames") != {str(profile): frame for profile, frame in FRAMES.items()} \
            or fixed.get("analysis_receiver_options") != RECEIVER_OPTIONS \
            or fixed.get("source") != (
                "Board B, firmware sdr8266-tx-fixed-2412 0.1.16, one explicit 2.4 GHz ISM fixed ASK frame per active capture; "
                "2412 MHz; 33.3333 bit/s; mark/space 32/63 with tone code 0; 1.2 s frame; 1400 ms hard gate; "
                "APWR code 32; explicit STOP and final source-off readback"
            ) \
            or fixed.get("receiver") != (
                "Board C, firmware sdr8266-rx-iqest 0.1.10; channel 1; 4096 IQ_EST samples; decimation 16; "
                "window k=11; fixed sp8esa-rf0-vga0 with RF/VGA readback 0/0; PLL offset 0; E4 values 1024, stride 4"
            ) \
            or fixed.get("idle_board") != "Board A, original rawburst 0.1.3 retained; radio off throughout" \
            or fixed.get("duration_limit") != "one 1.2 s frame per active row; no retries or replacement captures":
        _fail("fixed frames or receiver analysis options differ from the preregistration")
    geometry = fixed.get("geometry")
    if not isinstance(geometry, dict) or geometry.get("station_aliases") != {v: k for k, v in STATIONS.items()} \
            or not _is_int(geometry.get("antenna_center_spacing_cm")) \
            or geometry.get("antenna_center_spacing_cm") != 31 \
            or not _is_int(geometry.get("pcb_edge_gap_cm")) or geometry.get("pcb_edge_gap_cm") != 29 \
            or geometry.get("antenna_traces_same_direction") is not True \
            or geometry.get("boards_face") != "down" \
            or not _is_int(geometry.get("steel_rail_below_cm_approximately")) \
            or geometry.get("steel_rail_below_cm_approximately") != 20 \
            or geometry.get("surface") != "artexed gypsum board ceiling" \
            or geometry.get("receiver_position") != "right of middle source by one antenna-centre interval" \
            or not isinstance(geometry.get("nearby_power_cable"), str) \
            or not geometry["nearby_power_cable"].strip():
        _fail("setup geometry differs from the recorded 31 cm antenna-centre / 29 cm PCB-gap arrangement")

    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or len(schedule) != 36:
        _fail("frozen schedule must have exactly 36 rows")
    schedule_hash = _sha(plan.get("schedule_sha256"), "plan.schedule_sha256")
    if _compact_json_sha256(schedule) != schedule_hash or frozen.get("schedule_sha256") != schedule_hash:
        _fail("plan schedule digest does not match its rows")
    design = plan.get("design")
    if not isinstance(design, dict) or design.get("blocks") != [1, 2, 3, 4, 5, 6] \
            or design.get("profiles") != [0, 1, 2] or design.get("matched_pairs") != 18 \
            or design.get("captures") != 36:
        _fail("plan design dimensions differ from six blocks / three profiles / 18 pairs")
    order_rows = design.get("profile_order_by_block")
    if not isinstance(order_rows, list) or len(order_rows) != 6:
        _fail("plan must record a profile order for each of six blocks")
    orders: dict[int, list[int]] = {}
    all_orders = set(itertools.permutations((0, 1, 2)))
    for item in order_rows:
        if not isinstance(item, dict) or not _is_int(item.get("block")) or item["block"] in orders \
                or item["block"] not in range(1, 7) or not isinstance(item.get("profile_order"), list) \
                or len(item["profile_order"]) != 3 or any(not _is_int(p) for p in item["profile_order"]) \
                or tuple(item["profile_order"]) not in all_orders:
            _fail("plan profile-order rows are malformed")
        orders[item["block"]] = item["profile_order"]
    if set(orders) != set(range(1, 7)) or set(map(tuple, orders.values())) != all_orders:
        _fail("plan must use all six profile permutations once")

    by_pair: dict[str, list[dict[str, Any]]] = {}
    active_order: dict[int, list[int]] = {block: [] for block in range(1, 7)}
    active_first_counts = {profile: 0 for profile in range(3)}
    active_first_total = {profile: 0 for profile in range(3)}
    for index, row in enumerate(schedule, start=1):
        if not isinstance(row, dict):
            _fail(f"schedule row {index} must be an object")
        sequence = row.get("sequence")
        profile = row.get("profile")
        block = row.get("block")
        slot = row.get("pair_index_in_block")
        role = row.get("role")
        if not _is_int(sequence) or sequence != index or not _is_int(profile) or profile not in range(3) \
                or not _is_int(block) or block != (index - 1) // 6 + 1 \
                or not _is_int(slot) or slot not in range(1, 4) or role not in {"active", "off"} \
                or type(row.get("active_first")) is not bool:
            _fail(f"schedule row {index} has inconsistent sequence/block/profile fields")
        pair_id = f"b{block:02d}-p{profile}"
        capture_id = "e4c-" + pair_id + ("-on" if role == "active" else "-off")
        if row.get("pair_id") != pair_id or row.get("capture_id") != capture_id \
                or row.get("expected_frame_hex") != (FRAMES[profile] if role == "active" else None):
            _fail(f"schedule row {index} differs from its fixed profile/role identity")
        if role == "active":
            if slot != orders[block].index(profile) + 1:
                _fail(f"schedule pair slot differs from the frozen profile order in block {block}")
            active_order[block].append(profile)
            active_first_total[profile] += 1
            active_first_counts[profile] += int(row["active_first"])
        by_pair.setdefault(pair_id, []).append(row)
    if len(by_pair) != 18:
        _fail("schedule must contain 18 matched pairs")
    for pair_id, pair_rows in by_pair.items():
        if len(pair_rows) != 2 or {row["role"] for row in pair_rows} != {"active", "off"}:
            _fail(f"schedule pair {pair_id} is incomplete")
        active = next(row for row in pair_rows if row["role"] == "active")
        expected_roles = ["active", "off"] if active["active_first"] else ["off", "active"]
        if [row["role"] for row in pair_rows] != expected_roles or any(
                row["profile"] != active["profile"] or row["block"] != active["block"]
                or row["pair_index_in_block"] != active["pair_index_in_block"]
                or row["active_first"] is not active["active_first"] for row in pair_rows):
            _fail(f"schedule pair {pair_id} is not adjacent and order-consistent")
    for block in range(1, 7):
        if active_order[block] != orders[block]:
            _fail(f"schedule profile order differs from design in block {block}")
    if any(active_first_total[p] != 6 or active_first_counts[p] != 3 for p in range(3)):
        _fail("schedule active-first controls are not balanced three of six per profile")
    return plan, plan_hash, schedule_hash


def _state_info(board: Any, alias: str, profile: Mapping[str, Any], label: str, *, image: bool = True) -> dict[str, Any]:
    if not isinstance(board, dict):
        _fail(f"{label} is missing a board object")
    for field, wanted in {
        "device_alias": alias, "chip": "ESP8266EX", "flash_bytes": 4 * 1024 * 1024,
        "firmware": profile.get("firmware"), "version": profile.get("version"),
        "cpu_mhz": profile.get("cpu_mhz"), "serial_baud": profile.get("serial_baud"), "radio": "off",
    }.items():
        _same(board.get(field), wanted, f"{label}.{field}")
    if image:
        _same(board.get("app_image_sha256"), profile.get("app_image_sha256"), f"{label}.app_image_sha256")
    return board


_TX_OFF_FIELDS = {
    "chip": "ESP8266EX", "firmware": "sdr8266-tx-fixed-2412", "radio": "off",
    "tx_window_ms": 0, "shutdown_checks_passed": True, "tone_gate_off_readback": True,
    "pbus_teardown_ok": True, "manual_mode_off_readback": True, "wifi_off_readback": True,
    "tx_clock_disable_issued": True, "tx_clock_readback": False,
}


def _tx_off(info: Any, version: str, label: str) -> None:
    if not isinstance(info, dict):
        _fail(f"{label} lacks Board B TX status")
    for field, wanted in _TX_OFF_FIELDS.items():
        _same(info.get(field), wanted, f"{label}.{field}")
    _same(info.get("version"), version, f"{label}.version")


def _validate_session(session_bytes: bytes, plan: Mapping[str, Any], plan_hash: str) -> tuple[dict[str, Any], datetime, datetime, datetime, str]:
    session = _json_object(session_bytes, "completed session")
    for field, wanted in {
        "schema": SESSION_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
        "plan_sha256": plan_hash, "receiver_board": "Board C", "source_board": "Board B",
        "idle_board": "Board A", "identities_verified": True, "all_radios_off_verified": True,
        "original_images_restored_and_read_back": True,
    }.items():
        _same(session.get(field), wanted, f"session.{field}")
    phases: dict[str, tuple[dict[str, Any], datetime]] = {}
    for phase in ("preflight", "runtime_preflight", "postrun"):
        receipt = session.get(phase)
        if not isinstance(receipt, dict):
            _fail(f"session lacks {phase} device-state receipt")
        for field, wanted in {
            "schema": DEVICE_STATE_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
            "phase": phase, "plan_sha256": plan_hash, "all_radios_off_verified": True,
        }.items():
            _same(receipt.get(field), wanted, f"session.{phase}.{field}")
        when = _utc(receipt.get("created_utc"), f"session.{phase}.created_utc")
        boards = receipt.get("boards")
        if not isinstance(boards, dict) or set(boards) != set(ROLES):
            _fail(f"session.{phase} must identify A, B and C exactly once")
        profile_phase = "session" if phase == "runtime_preflight" else "original"
        for alias in ROLES:
            board = _state_info(boards[alias], alias, plan["role_profiles"][alias][profile_phase], f"session.{phase}.{alias}")
            if alias == "Board B":
                _tx_off(board, plan["role_profiles"][alias][profile_phase]["version"], f"session.{phase}.Board B")
        phases[phase] = (receipt, when)
    pre_receipt, pre_time = phases["preflight"]
    runtime_receipt, runtime_time = phases["runtime_preflight"]
    post_receipt, post_time = phases["postrun"]
    if not (pre_time < runtime_time < post_time):
        _fail("preflight, runtime-preflight and postrun receipts are not ordered")
    for alias in ROLES:
        before = pre_receipt["boards"][alias]
        after = post_receipt["boards"][alias]
        for field in ("firmware", "version", "cpu_mhz", "serial_baud", "app_image_sha256"):
            _same(after.get(field), before.get(field), f"restored {alias}.{field}")
    return session, pre_time, runtime_time, post_time, _compact_json_sha256(runtime_receipt)


def _reference(reference: Any, label: str, evidence: Mapping[str, bytes], used_paths: set[str], used_hashes: set[str]) -> tuple[dict[str, str], bytes]:
    if not isinstance(reference, dict):
        _fail(f"{label} reference is missing")
    path = _safe_path(reference.get("path"), f"{label}.path")
    digest = _sha(reference.get("sha256"), f"{label}.sha256")
    if path in used_paths:
        _fail(f"duplicate evidence path: {path}")
    if digest in used_hashes:
        _fail(f"duplicate evidence content hash: {digest}")
    used_paths.add(path)
    used_hashes.add(digest)
    data = evidence.get(path)
    if type(data) is not bytes:
        _fail(f"referenced evidence file is missing or not bytes: {path}")
    if _sha256(data) != digest:
        _fail(f"evidence SHA-256 mismatch: {path}")
    return {"path": path, "sha256": digest}, data


def _status_time(value: Any, alias: str, plan: Mapping[str, Any], label: str) -> datetime:
    if not isinstance(value, dict) or value.get("result") != "PASS" or value.get("claim_class") != "PHYSICAL" \
            or value.get("device_alias") != alias or value.get("action") != "status" \
            or value.get("radio_off_verified") is not True:
        _fail(f"{label} is not a passing radio-off status for {alias}")
    profile = plan["role_profiles"][alias]["session"]
    _same(value.get("query_baud"), profile["serial_baud"], f"{label}.query_baud")
    firmware = value.get("firmware")
    if not isinstance(firmware, dict):
        _fail(f"{label}.firmware is missing")
    for field, wanted in {
        "chip": "ESP8266EX", "firmware": profile["firmware"], "version": profile["version"],
        "cpu_mhz": profile["cpu_mhz"], "radio": "off", "flash_bytes": 4 * 1024 * 1024,
    }.items():
        _same(firmware.get(field), wanted, f"{label}.firmware.{field}")
    return _utc(value.get("created_utc"), f"{label}.created_utc")


def _validate_templates(templates_bytes: bytes, plan: Mapping[str, Any]) -> tuple[dict[str, list[float]], set[str], set[str]]:
    artifact = _json_object(templates_bytes, "frozen reference templates")
    if artifact.get("schema") != TEMPLATE_SCHEMA \
            or artifact.get("physical_operations") != "NOT_RUN" \
            or artifact.get("hardware_accessed") is not False \
            or artifact.get("radio_emission") is not False:
        _fail("unsupported frozen reference-template schema")
    template_hash = _canonical_text_sha256(templates_bytes)
    if template_hash != str(plan.get("reference_template_sha256", "")).lower():
        _fail("reference templates do not match the plan's pinned artifact hash")
    frozen_inputs = plan.get("frozen_inputs")
    if not isinstance(frozen_inputs, dict) or frozen_inputs.get("template_sha256") != template_hash:
        _fail("reference template bytes do not match plan.frozen_inputs.template_sha256")
    templates = artifact.get("templates")
    if not isinstance(templates, dict) or set(templates) != {"0", "1", "2"}:
        _fail("frozen templates must contain profile keys 0, 1 and 2")
    parsed: dict[str, list[float]] = {}
    digest_bytes = bytearray()
    for profile in ("0", "1", "2"):
        values = templates[profile]
        if not isinstance(values, list) or len(values) != 24 or any(not _is_number(v) for v in values):
            _fail(f"profile {profile} template must contain 24 finite values")
        parsed[profile] = [float(value) for value in values]
        for value in parsed[profile]:
            digest_bytes.extend(struct.pack("<d", value))
    if _sha256(bytes(digest_bytes)) != artifact.get("template_value_sha256"):
        _fail("frozen template value hash does not match the pinned vectors")
    old_hashes: set[str] = set()
    old_paths: set[str] = set()
    ledger = artifact.get("old_capture_exclusion_ledger", [])
    if not isinstance(ledger, list):
        _fail("old-capture exclusion ledger must be an array")
    for row in ledger:
        if not isinstance(row, dict):
            _fail("old-capture exclusion row must be an object")
        for field in ("raw_sha256", "sidecar_sha256", "metadata_sha256"):
            old_hashes.add(_sha(row.get(field), f"old exclusion {field}"))
        for field in ("raw_path", "sidecar_path", "metadata_path"):
            old_paths.add(_safe_path(row.get(field), f"old exclusion {field}"))
    return parsed, old_hashes, old_paths


def _bits(byte_values: bytes) -> list[int]:
    return [(value >> shift) & 1 for value in byte_values for shift in range(7, -1, -1)]


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    left_mean = sum(left) / len(left)
    right_mean = sum(right) / len(right)
    xx = yy = xy = 0.0
    for a, b in zip(left, right):
        x = a - left_mean
        y = b - right_mean
        xx += x * x
        yy += y * y
        xy += x * y
    denominator = math.sqrt(xx * yy)
    return max(-1.0, min(1.0, xy / denominator)) if denominator else None


def _preamble_receiver(samples: list[float], sample_rate: float) -> dict[str, Any] | None:
    """Port the pinned header-only receiver search; expected payload is never seen."""
    if len(samples) < 64 or not all(math.isfinite(value) for value in samples) \
            or not math.isfinite(sample_rate) or sample_rate <= 0:
        return None
    prefix = [0.0]
    for value in samples:
        prefix.append(prefix[-1] + value)

    def integral(position: float) -> float:
        index = math.floor(position)
        return prefix[index] + ((position - index) * samples[index] if index < len(samples) else 0.0)

    aperture = 0.6
    header = _bits(bytes.fromhex("55d3"))
    nominal = sample_rate * 0.03
    selected: tuple[int, float, float, list[float]] | None = None
    candidates = 0
    for step in range(61):
        factor = 1.0 - 0.03 + 0.06 * step / 60
        period = nominal * factor
        last = math.floor(len(samples) - 40 * period)
        for start in range(max(0, last + 1)):
            levels: list[float] = []
            for symbol in range(16):
                low = start + (symbol + (1 - aperture) / 2) * period
                high = low + aperture * period
                levels.append((integral(high) - integral(low)) / (high - low))
            score = _pearson(levels, [float(bit) for bit in header])
            if score is None:
                # tools/research_estimator_dsp.mjs defines zero correlation for
                # a zero-energy window; keep that candidate in the fixed scan.
                score = 0.0
            candidates += 1
            if selected is None or score > selected[2] + 1e-12 \
                    or abs(score - selected[2]) <= 1e-12 and abs(factor - 1) < abs(selected[1] - 1):
                selected = (start, factor, score, levels)
    if selected is None:
        return None
    start, factor, score, header_levels = selected
    high = sum(value for value, bit in zip(header_levels, header) if bit) / sum(header)
    low_count = len(header) - sum(header)
    low = sum(value for value, bit in zip(header_levels, header) if not bit) / low_count
    threshold = (high + low) / 2
    mark_minus_space = high - low
    period = nominal * factor
    levels: list[float] = []
    for symbol in range(40):
        lo = start + (symbol + (1 - aperture) / 2) * period
        hi = lo + aperture * period
        levels.append((integral(hi) - integral(lo)) / (hi - lo))
    decisions = [1 if value > threshold else 0 for value in levels]
    header_errors = sum(decisions[i] != header[i] for i in range(16))
    accepted = score >= 0.65 and header_errors <= 1 and high > low
    return {
        "candidates": candidates,
        "start_sample": start,
        "period_samples": period,
        "clock_factor": factor,
        "score": score,
        "header_errors": header_errors,
        "accepted": accepted,
        "threshold": threshold,
        "mark_minus_space": mark_minus_space,
        "levels": levels,
    }

def _crc8(values: list[int]) -> int:
    value = 0
    for byte in values:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ 0x07) & 0xFF if value & 0x80 else (value << 1) & 0xFF
    return value


def _decode_frame(fit: Mapping[str, Any]) -> tuple[str, bool]:
    levels = fit["levels"]
    threshold = fit["threshold"]
    span = fit["mark_minus_space"]
    bits = [int((value - threshold) / span > 0.0) for value in levels]
    decoded: list[int] = []
    for offset in range(0, 40, 8):
        value = 0
        for bit in bits[offset:offset + 8]:
            value = (value << 1) | bit
        decoded.append(value)
    return "".join(f"{value:02x}" for value in decoded), _crc8(decoded[1:4]) == decoded[4]


def _raw_summary(samples: list[float]) -> dict[str, Any]:
    maximum = max((abs(value) for value in samples), default=0.0)
    mean = sum(samples) / len(samples)
    median_values = sorted(samples)
    middle = len(median_values) // 2
    median = median_values[middle] if len(median_values) % 2 else (median_values[middle - 1] + median_values[middle]) / 2
    rms = 0.0 if maximum == 0 else maximum * math.sqrt(sum((value / maximum) ** 2 for value in samples) / len(samples))
    return {"count": len(samples), "mean": mean, "median": median, "rms": rms,
            "scale": "unsigned raw E4 register values; uncalibrated"}


def _profile_margin(correlations: Mapping[str, Any], profile: int) -> float | None:
    scores = [correlations.get(str(index)) for index in range(3)]
    if any(not _is_number(score) for score in scores):
        return None
    return float(scores[profile]) - max(float(scores[index]) for index in range(3) if index != profile)


def _exact_profile_order(pairs_by_cell: Mapping[tuple[int, int], dict[str, Any]], plan: Mapping[str, Any]) -> dict[str, Any]:
    orders_by_block = [
        next(row["profile_order"] for row in plan["design"]["profile_order_by_block"] if row["block"] == block)
        for block in range(1, 7)
    ]
    def statistics(orders: tuple[tuple[int, ...], ...] | list[list[int]]) -> tuple[float, float, float] | None:
        active: list[float] = []
        off: list[float] = []
        for block, order in enumerate(orders, start=1):
            for slot, assigned_profile in enumerate(order, start=1):
                pair = pairs_by_cell.get((block, slot))
                if pair is None:
                    return None
                active_margin = _profile_margin(pair["active_correlations_by_profile"], assigned_profile)
                off_margin = _profile_margin(pair["off_correlations_by_profile"], assigned_profile)
                if active_margin is None or off_margin is None:
                    return None
                active.append(active_margin)
                off.append(off_margin)
        active_mean = sum(active) / 18
        off_mean = sum(off) / 18
        return active_mean, off_mean, active_mean - off_mean

    observed = statistics(orders_by_block)
    if observed is None:
        return {"status": "BLOCKED", "reason": "all 18 pairs need finite active/off correlations to all three frozen templates", "assignments": 0}
    at_least_active = at_least_difference = assignments = 0
    for assignment in itertools.permutations(tuple(itertools.permutations((0, 1, 2)))):
        candidate = statistics(assignment)
        if candidate is None:
            return {"status": "BLOCKED", "reason": "an assignment has incomplete correlations", "assignments": 0}
        if candidate[0] >= observed[0] - 1e-12:
            at_least_active += 1
        if candidate[2] >= observed[2] - 1e-12:
            at_least_difference += 1
        assignments += 1
    return {
        "status": "COMPUTED", "assignments": assignments,
        "statistic_mean_active_profile_margin": observed[0],
        "statistic_mean_off_profile_margin": observed[1],
        "statistic_mean_active_minus_off_profile_margin": observed[2],
        "p_value_active_profile_margin_one_sided": at_least_active / assignments,
        "p_value_one_sided": at_least_difference / assignments,
        "role": "PRIMARY_PROFILE_SPECIFIC_SHAPE_TEST",
        "ties_counted": True,
    }


def _exact_source_state(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    if len(pairs) != 18 or any(not _is_number(pair.get("active_score")) or not _is_number(pair.get("off_score"))
                               for pair in pairs):
        return {"status": "BLOCKED", "reason": "all 18 complete finite matched shape-score pairs are required", "assignments": 0}
    by_profile = {profile: sorted((row for row in pairs if row["profile"] == profile), key=lambda row: row["block"])
                  for profile in range(3)}
    if any(len(rows) != 6 for rows in by_profile.values()):
        return {"status": "BLOCKED", "reason": "exactly six matched pairs per profile are required", "assignments": 0}
    observed = sum(row["active_score"] - row["off_score"] for row in pairs) / 18
    choices = tuple(itertools.combinations(range(6), 3))
    at_least = assignments = 0
    for selected in itertools.product(choices, repeat=3):
        total = 0.0
        for profile in range(3):
            active_first_indexes = set(selected[profile])
            for index, pair in enumerate(by_profile[profile]):
                first_minus_second = pair["first_score"] - pair["second_score"]
                total += first_minus_second if index in active_first_indexes else -first_minus_second
        if total / 18 >= observed - 1e-12:
            at_least += 1
        assignments += 1
    return {
        "status": "COMPUTED", "statistic_mean_active_minus_off": observed,
        "assignments": assignments, "p_value_one_sided": at_least / assignments,
        "role": "SECONDARY_SOURCE_STATE_ASSOCIATION", "ties_counted": True,
    }


def _source_state_off(info: Any, label: str) -> None:
    if not isinstance(info, dict):
        _fail(f"{label} TX INFO is missing")
    for field, wanted in _TX_OFF_FIELDS.items():
        _same(info.get(field), wanted, f"{label}.{field}")
    _same(info.get("version"), "0.1.16", f"{label}.version")


def _verify_source_state(state: dict[str, Any], planned: Mapping[str, Any], plan_hash: str) -> dict[str, Any] | None:
    active = planned["role"] == "active"
    expected_phase = "post_active" if active else "off_capture"
    for field, wanted in {
        "schema": SOURCE_STATE_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
        "plan_sha256": plan_hash, "device_alias": "Board B", "capture_id": planned["capture_id"],
        "sequence": planned["sequence"], "role": planned["role"], "phase": expected_phase,
    }.items():
        _same(state.get(field), wanted, f"source state.{field}")
    _source_state_off(state.get("pre_info"), planned["capture_id"] + " pre-info")
    _source_state_off(state.get("post_info"), planned["capture_id"] + " post-info")
    trace = state.get("command_trace")
    if not isinstance(trace, list) or any(not isinstance(entry, str) for entry in trace):
        _fail(f"{planned['capture_id']} source-state command trace is malformed")
    starts = [entry for entry in trace if _START_RE.match(entry)]
    if not active:
        if starts or trace != ["INFO", "INFO"] or state.get("transmission_control") is not None:
            _fail(f"{planned['capture_id']} source-off row contains TX activity")
        for field, wanted in {
            "tx_start_count": 0, "start_command_sent": False, "start_verified": False,
            "frame_complete_verified": False, "stop_verified": True, "estop_command_sent": False,
            "frame_profile_id": None, "frame_hex": None,
        }.items():
            _same(state.get(field), wanted, f"{planned['capture_id']}.{field}")
        return None

    control = state.get("transmission_control")
    if not isinstance(control, dict) or len(starts) != 1:
        _fail(f"{planned['capture_id']} active row lacks exactly one START and a control block")
    expected_frame = FRAMES[planned["profile"]]
    for field, wanted in {
        "tx_start_count": 1, "start_command_sent": True, "start_verified": True,
        "frame_complete_verified": True, "stop_verified": True, "estop_command_sent": False,
        "frame_profile_id": planned["profile"], "frame_hex": expected_frame,
    }.items():
        _same(state.get(field), wanted, f"{planned['capture_id']}.{field}")
    configuration = control.get("configuration")
    expected_config = {
        "frame_profile_id": planned["profile"], "frame_hex": expected_frame,
        "center_frequency_hz": 2_412_000_000, "apwr_code": 32,
        "frame_modulation": "ASK", "ask_mark": 32, "ask_space": 63,
        "tone_code": 0, "space_is_attenuated_carrier": True,
        "frame_duration_s": 1.2, "hard_gate_deadline_ms": 1400,
    }
    if not isinstance(configuration, dict):
        _fail(f"{planned['capture_id']} active configuration is missing")
    for field, wanted in expected_config.items():
        _same(configuration.get(field), wanted, f"{planned['capture_id']}.configuration.{field}")
    rate = configuration.get("symbol_rate_bps")
    if not _is_number(rate) or abs(float(rate) - (100.0 / 3.0)) > 1e-6:
        _fail(f"{planned['capture_id']} source symbol rate differs from 100/3 bit/s")
    for field in ("arm_command_sent", "start_command_sent", "start_verified", "frame_complete_verified", "stop_verified"):
        _same(control.get(field), True, f"{planned['capture_id']}.control.{field}")
    _same(control.get("estop_command_sent"), False, f"{planned['capture_id']}.control.estop_command_sent")
    timeout = control.get("host_natural_stop_wait_timeout_s")
    if not _is_number(timeout) or not 0 < float(timeout) <= 1.75:
        _fail(f"{planned['capture_id']} natural-stop wait is outside the 1.75 s bound")
    stop = control.get("frame_stop_response")
    if not isinstance(stop, str) or not stop.startswith("TX_STOPPED reason=frame-complete"):
        _fail(f"{planned['capture_id']} lacks a natural frame-complete TX stop response")
    stop_fields = _response_fields(stop, "TX_STOPPED", f"{planned['capture_id']} stop response")
    expected_stop = {
        "reason": "frame-complete", "radio": "off", "shutdown_checks_passed": "1",
        "gate_off_readback": "1", "pbus_teardown_ok": "1", "manual_mode_off_readback": "1",
        "wifi_off_readback": "1", "tx_clock_disable_issued": "1", "tx_clock_readback": "false",
        "previous_active": "1", "previous_gate_active": "1", "tx_mode": "fixed-ask-frame",
        "frame_profile_id": str(planned["profile"]), "frame_bits_started": "40",
        "frame_symbol_updates": "39", "pilot_pattern_bits": "none", "long_code_pilot_bits": "none",
        "long_code_pilot_symbols": "0", "previous_pll_offset_units": "0",
        "pll_offset_center_restore_issued": "0",
    }
    if set(stop_fields) != set(expected_stop) | {"frame_max_symbol_lateness_us"} \
            or any(stop_fields.get(key) != value for key, value in expected_stop.items()):
        _fail(f"{planned['capture_id']} TX stop does not prove frame completion and safe-off")
    lateness = stop_fields.get("frame_max_symbol_lateness_us", "")
    if re.fullmatch(r"(?:0|[1-9][0-9]*)", lateness) is None or int(lateness) > 500:
        _fail(f"{planned['capture_id']} TX stop exceeds the symbol-lateness bound")
    expected_start_command = "TX START ASK_LEVEL_FRAME" if planned["profile"] == 0 else f"TX START ASK_LEVEL_FRAME PROFILE {planned['profile']}"
    if control.get("device_alias") != "Board B" \
            or control.get("arm_response") != "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed" \
            or control.get("start_command") != expected_start_command:
        _fail(f"{planned['capture_id']} source arm/start command differs from the fixed protocol")
    start_fields = _response_fields(control.get("start_response"), "TX_STARTING", f"{planned['capture_id']} start response")
    expected_start = {
        "mode": "fixed-ask-frame", "frame_profile_id": str(planned["profile"]), "frame_hex": expected_frame,
        "bits": "40", "symbol_ms": "30", "ask_mark": "32", "ask_space": "63", "space_gate": "on",
        "gate": "ASK", "max_symbol_lateness_us": "500", "sdk_timer_gate_deadline_ms": "1400",
        "channel": "1", "center_mhz": "2412", "tone_k": "0", "apwr_code": "32",
        "analog_scale_return_code": "32", "measured_rf_power": "false",
    }
    if start_fields != expected_start:
        _fail(f"{planned['capture_id']} source start response differs from the fixed ASK frame")
    expected_trace = ["INFO", "TX ARM LOW_POWER_ISM_2412", expected_start_command, "RX " + stop, "INFO"]
    if trace != expected_trace:
        _fail(f"{planned['capture_id']} source command trace differs from the single-frame transaction")
    _tx_off(control.get("firmware"), "0.1.16", planned["capture_id"] + " pre-arm INFO")
    _tx_off(control.get("final_info"), "0.1.16", planned["capture_id"] + " final INFO")
    if control.get("firmware") != state.get("pre_info") or control.get("final_info") != state.get("post_info"):
        _fail(f"{planned['capture_id']} active control does not bind source-state readbacks")
    return control


def _response_fields(response: Any, prefix: str, label: str) -> dict[str, str]:
    if not isinstance(response, str):
        _fail(f"{label} is missing")
    parts = response.split()
    if not parts or parts[0] != prefix:
        _fail(f"{label} has the wrong response prefix")
    fields: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            _fail(f"{label} contains an unrecognized token")
        key, value = part.split("=", 1)
        if not key or key in fields:
            _fail(f"{label} contains a duplicate or empty response field")
        fields[key] = value
    return fields


def _analyze_row(raw: bytes, rate: float, planned: Mapping[str, Any], refs: Mapping[str, Mapping[str, str]]) -> dict[str, Any]:
    samples = [float(value[0]) for value in struct.iter_unpack("<I", raw)]
    fit = _preamble_receiver(samples, rate)
    complete = fit is not None and len(fit["levels"]) == 40 and math.isfinite(fit["threshold"]) \
        and math.isfinite(fit["mark_minus_space"]) and fit["mark_minus_space"] != 0
    tail = [(value - fit["threshold"]) / fit["mark_minus_space"] for value in fit["levels"][16:]] if complete else None
    frame, crc_valid = _decode_frame(fit) if complete else (None, None)
    expected = planned["expected_frame_hex"] or FRAMES[planned["profile"]]
    return {
        **planned,
        "raw_path": refs["raw"]["path"], "raw_sha256": refs["raw"]["sha256"],
        "sidecar_path": refs["sidecar"]["path"], "sidecar_sha256": refs["sidecar"]["sha256"],
        "metadata_path": refs["metadata"]["path"], "metadata_sha256": refs["metadata"]["sha256"],
        "source_state_path": refs["source_state"]["path"], "source_state_sha256": refs["source_state"]["sha256"],
        "binding_path": refs["binding"]["path"], "binding_sha256": refs["binding"]["sha256"],
        "sample_count": len(samples), "sample_rate_hz_reported": rate,
        "raw_scalar": _raw_summary(samples),
        "header_fit": None if not complete else {
            "candidates": fit["candidates"], "start_sample": fit["start_sample"],
            "period_samples": fit["period_samples"], "clock_factor": fit["clock_factor"],
            "score": fit["score"], "header_errors": fit["header_errors"], "accepted": fit["accepted"],
            "threshold": fit["threshold"], "mark_minus_space": fit["mark_minus_space"],
        },
        "fit_error": None if complete else "no complete nonzero-span 40-symbol header-locked frame window",
        "fit_complete": complete,
        "decoded_frame_hex": frame,
        "decoded_crc_valid": crc_valid,
        "exact_expected_frame_and_crc": bool(frame == expected and crc_valid),
        "normalized_tail": tail,
    }


def replay_e4_board_c_v2(
    plan_bytes: bytes,
    capture_manifest_bytes: bytes,
    session_bytes: bytes,
    evidence_files: Mapping[str, bytes],
    templates_bytes: bytes,
) -> dict[str, Any]:
    """Validate bytes independently, then recompute fixed decoding and gates.

    The capture manifest's ``replay_ready`` field, if supplied, is deliberately
    ignored. Acceptance follows the independently recomputed checks below.
    """
    if not isinstance(evidence_files, Mapping) or any(not isinstance(path, str) or type(data) is not bytes
                                                      for path, data in evidence_files.items()):
        _fail("evidence_files must map relative paths to bytes")
    plan, plan_hash, schedule_hash = _validate_plan(plan_bytes)
    templates, old_hashes, old_paths = _validate_templates(templates_bytes, plan)
    session, pre_time, runtime_time, post_time, runtime_hash = _validate_session(session_bytes, plan, plan_hash)
    capture = _json_object(capture_manifest_bytes, "incomplete capture manifest")
    for field, wanted in {
        "schema": CAPTURE_SCHEMA, "claim_class": "PHYSICAL", "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
    }.items():
        _same(capture.get(field), wanted, f"capture manifest.{field}")
    if capture.get("runtime_preflight_sha256") != runtime_hash:
        _fail("capture runtime-preflight hash differs from the session receipt")
    if capture.get("roles") != {"receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A"}:
        _fail("capture manifest role aliases do not match the v2 role assignment")
    records = capture.get("records")
    if not isinstance(records, list) or len(records) != 36 or capture.get("planned_rows") != 36 \
            or capture.get("completed_rows") != 36 or capture.get("capture_complete") is not True \
            or capture.get("result") != "CAPTURE_COMPLETE_RESTORATION_PENDING":
        _fail("capture manifest is partial or does not contain all 36 scheduled rows")
    if capture.get("failure") not in (None, {}):
        _fail("capture manifest records a failure")
    physical_binding = session.get("physical_evidence")
    if not isinstance(physical_binding, dict):
        _fail("session lacks the completed physical-evidence binding")
    capture_binding = physical_binding.get("capture_manifest")
    expected_capture_binding = {
        "sha256": _sha256(capture_manifest_bytes),
        "records_sha256": _compact_json_sha256(records),
        "record_count": 36,
    }
    for field, wanted in {
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
    }.items():
        _same(physical_binding.get(field), wanted, f"session.physical_evidence.{field}")
    _same(capture_binding, expected_capture_binding, "session.physical_evidence.capture_manifest")
    capture_created = _utc(capture.get("created_utc"), "capture manifest.created_utc")
    capture_started_claim = _utc(capture.get("capture_started_utc"), "capture manifest.capture_started_utc")
    capture_completed_claim = _utc(capture.get("capture_completed_utc"), "capture manifest.capture_completed_utc")
    if not (pre_time < runtime_time <= capture_created <= capture_started_claim <= capture_completed_claim <= post_time):
        _fail("capture manifest timestamps are not enclosed by session receipts")

    used_paths: set[str] = set()
    used_hashes: set[str] = set()
    used_old_hashes: set[str] = set()
    parsed: list[dict[str, Any]] = []
    pair_members: dict[str, list[dict[str, Any]]] = {}
    pair_cells: dict[tuple[int, int], dict[str, Any]] = {}
    previous_completed: datetime | None = None
    first_started: datetime | None = None
    last_completed: datetime | None = None
    for index, (record_value, planned) in enumerate(zip(records, plan["schedule"]), start=1):
        if not isinstance(record_value, dict):
            _fail(f"capture manifest row {index} must be an object")
        record = record_value
        identity_fields = ("sequence", "capture_id", "block", "pair_index_in_block", "pair_id", "profile", "role", "active_first", "expected_frame_hex")
        for field in identity_fields:
            _same(record.get(field), planned.get(field), f"row {index}.{field}")
        refs: dict[str, dict[str, str]] = {}
        payloads: dict[str, bytes] = {}
        for kind in (
                "raw", "sidecar", "metadata", "cf32", "cf32_metadata",
                "source_state", "binding"):
            refs[kind], payloads[kind] = _reference(record.get(kind), f"row {index}.{kind}", evidence_files, used_paths, used_hashes)
        if any(refs[kind]["sha256"] in old_hashes for kind in ("raw", "sidecar", "metadata")) \
                or any(refs[kind]["path"] in old_paths for kind in ("raw", "sidecar", "metadata")):
            _fail(f"row {index} overlaps a frozen historical raw/sidecar/metadata identity")
        for kind in ("raw", "sidecar", "metadata"):
            if refs[kind]["sha256"] in used_old_hashes:
                _fail(f"row {index} reuses a historical capture hash")
            used_old_hashes.add(refs[kind]["sha256"])
        raw = payloads["raw"]
        if len(raw) != 4096:
            _fail(f"row {index} raw capture is not exactly 1024 little-endian u32 values")
        cf32 = payloads["cf32"]
        if len(cf32) != 4096 * 2 * 4:
            _fail(f"row {index} CF32 capture is not exactly 4096 complex float32 samples")
        if any(not math.isfinite(value[0]) for value in struct.iter_unpack("<f", cf32)):
            _fail(f"row {index} CF32 capture contains a non-finite float32 sample")
        sidecar = _json_object(payloads["sidecar"], f"row {index} sidecar")
        metadata = _json_object(payloads["metadata"], f"row {index} E4 metadata")
        cf32_metadata = _json_object(payloads["cf32_metadata"], f"row {index} CF32 metadata")
        source = _json_object(payloads["source_state"], f"row {index} source-state")
        binding = _json_object(payloads["binding"], f"row {index} acquisition binding")
        control = _verify_source_state(source, planned, plan_hash)
        if control is not None and sidecar.get("transmission_control") != control:
            _fail(f"row {index} receiver sidecar does not bind its active TX control")
        if control is None and sidecar.get("transmission_control") is not None:
            _fail(f"row {index} source-off sidecar contains TX control")
        for field, wanted in {
            "schema": SIDECAR_SCHEMA, "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board C",
            "channel": 1, "requested_samples": 4096, "received_samples": 4096,
            "sample_decimation": 16, "window_k": 11, "receiver_prepared_before_capture": True,
            "receiver_prepare_pll_offset_units": 0, "transmitter_state_verified_off": True,
        }.items():
            _same(sidecar.get(field), wanted, f"row {index}.sidecar.{field}")
        firmware = sidecar.get("firmware")
        expected_firmware = {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest", "version": "0.1.10", "radio": "off",
            "rx_gain_capture_profile": "sp8esa-rf0-vga0", "rx_gain_capture_rf": 0,
            "rx_gain_capture_vga": 0, "rx_pll_offset_units": 0,
        }
        if not isinstance(firmware, dict):
            _fail(f"row {index} receiver firmware metadata is missing")
        for field, wanted in expected_firmware.items():
            _same(firmware.get(field), wanted, f"row {index}.firmware.{field}")
        preparation = sidecar.get("receiver_preparation")
        if not isinstance(preparation, dict):
            _fail(f"row {index} fixed gain preparation is missing")
        for field, wanted in {"readback_verified": True, "gain_profile": "sp8esa-rf0-vga0", "rf_gain_code": 0, "vga_gain_code": 0}.items():
            _same(preparation.get(field), wanted, f"row {index}.receiver_preparation.{field}")
        e4 = sidecar.get("e4_series")
        if not isinstance(e4, dict):
            _fail(f"row {index} E4 metadata link is missing")
        raw_name = PurePosixPath(refs["raw"]["path"]).name
        metadata_name = PurePosixPath(refs["metadata"]["path"]).name
        cf32_name = PurePosixPath(refs["cf32"]["path"]).name
        cf32_metadata_name = PurePosixPath(refs["cf32_metadata"]["path"]).name
        if any(PurePosixPath(refs["raw"]["path"]).parent != PurePosixPath(refs[kind]["path"]).parent
               for kind in ("metadata", "sidecar", "cf32", "cf32_metadata")):
            _fail(f"row {index} E4, CF32, sidecar and metadata paths are not siblings")
        expected_e4 = {
            "raw_file": raw_name, "raw_sha256": refs["raw"]["sha256"], "metadata_file": metadata_name,
            "metadata_sha256": refs["metadata"]["sha256"], "sample_count": 1024, "sample_stride": 4,
            "paired_iq_file": cf32_name,
        }
        for field, wanted in expected_e4.items():
            _same(e4.get(field), wanted, f"row {index}.e4_series.{field}")
        rate = e4.get("sample_rate_hz_derived")
        if not _is_number(rate) or float(rate) <= 0:
            _fail(f"row {index} sample rate must be a positive finite number")
        expected_meta = {
            "format": "SDR8266-E4U32-v1", "endianness": "little", "register": "0x600005E4",
            "raw_file": raw_name, "raw_sha256": refs["raw"]["sha256"], "sample_count": 1024,
            "iq_sample_stride": 4, "sample_decimation": 16, "estimator_window_k": 11,
            "paired_iq_file": cf32_name,
        }
        for field, wanted in expected_meta.items():
            _same(metadata.get(field), wanted, f"row {index}.metadata.{field}")
        meta_rate = metadata.get("e4_sample_rate_hz_derived")
        if not _is_number(meta_rate) or abs(float(meta_rate) - float(rate)) > 1e-9:
            _fail(f"row {index} E4 metadata and sidecar sample rates differ")
        expected_cf32 = {
            "format": "complex-f32-le-interleaved-iq", "claim_class": "PHYSICAL",
            "device_alias": "Board C", "sample_count": 4096, "iq_order": "I,Q",
            "scale": "dimensionless linear; not calibrated RF amplitude",
            "capture_mode": "physical-rx-finite-iq-estimator", "estimator_channel": 1,
            "estimator_window_k": 11, "sample_decimation": 16,
            "requested_pll_offset_units": 0, "receiver_prepare_pll_offset_units": 0,
            "e4_holdout": {field: planned[field] for field in identity_fields},
        }
        for field, wanted in expected_cf32.items():
            _same(cf32_metadata.get(field), wanted, f"row {index}.cf32_metadata.{field}")
        cf32_rate = cf32_metadata.get("sample_rate_hz")
        if not _is_number(cf32_rate) or abs(float(cf32_rate) / 4.0 - float(rate)) > max(1e-9, abs(float(rate)) * 1e-9):
            _fail(f"row {index} CF32 cadence does not match the fixed E4 stride")
        for field, wanted in {
            "complex_file": cf32_name, "complex_sha256": refs["cf32"]["sha256"],
            "metadata_file": cf32_metadata_name,
            "metadata_sha256": refs["cf32_metadata"]["sha256"],
            "complex_metadata_file": cf32_metadata_name,
            "complex_metadata_sha256": refs["cf32_metadata"]["sha256"],
        }.items():
            _same(sidecar.get(field), wanted, f"row {index}.sidecar.{field}")
        holdout = sidecar.get("e4_holdout")
        for field in identity_fields:
            _same(holdout.get(field) if isinstance(holdout, dict) else None, planned.get(field), f"row {index}.e4_holdout.{field}")

        source_created = _utc(source.get("created_utc"), f"row {index}.source_state.created_utc")
        idle_pre = _status_time(record.get("idle_board_pre_info"), "Board A", plan, f"row {index}.idle_pre")
        idle_post = _status_time(record.get("idle_board_post_info"), "Board A", plan, f"row {index}.idle_post")
        for field, wanted in {
            "schema": BINDING_SCHEMA, "claim_class": "PHYSICAL", "result": "PASS",
            "plan_sha256": plan_hash, "schedule_sha256": schedule_hash,
            "receiver_alias": "Board C", "source_alias": "Board B", "idle_alias": "Board A",
        }.items():
            _same(binding.get(field), wanted, f"row {index}.binding.{field}")
        for field in identity_fields:
            _same(binding.get(field), planned.get(field), f"row {index}.binding.{field}")
        for field in ("raw", "sidecar", "metadata", "cf32", "cf32_metadata", "source_state"):
            _same(binding.get(field), refs[field], f"row {index}.binding.{field}")
        started = _utc(binding.get("started_utc"), f"row {index}.binding.started_utc")
        completed = _utc(binding.get("completed_utc"), f"row {index}.binding.completed_utc")
        if not (started <= idle_pre <= idle_post <= source_created <= completed):
            _fail(f"row {index} idle checks/source-state fall outside its capture interval")
        if started < pre_time or completed > post_time or previous_completed is not None and started <= previous_completed:
            _fail(f"row {index} capture interval is outside session bounds or overlaps its predecessor")
        if previous_completed is None:
            first_started = started
        previous_completed = completed
        last_completed = completed

        parsed_row = _analyze_row(raw, float(rate), planned, refs)
        if parsed_row["fit_complete"]:
            correlations = {str(profile): _pearson(parsed_row["normalized_tail"], templates[str(profile)]) for profile in range(3)}
        else:
            correlations = {str(profile): None for profile in range(3)}
        parsed_row["shape_correlations_by_profile_template"] = correlations
        parsed_row["shape_correlation_to_profile_template"] = correlations[str(planned["profile"])]
        parsed_row["shape_correlation_to_wrong_profile_templates"] = {
            str(profile): correlations[str(profile)] for profile in range(3) if profile != planned["profile"]
        }
        del parsed_row["normalized_tail"]
        parsed.append(parsed_row)
        pair_members.setdefault(planned["pair_id"], []).append(parsed_row)

    if set(evidence_files) != used_paths:
        extra = sorted(set(evidence_files) - used_paths)
        missing = sorted(used_paths - set(evidence_files))
        _fail(f"evidence mapping differs from referenced files (extra={extra[:2]}, missing={missing[:2]})")
    if first_started is None or last_completed is None or capture_started_claim != first_started or capture_completed_claim < last_completed:
        _fail("capture manifest does not describe the exact verified capture interval")
    if capture_completed_claim > post_time:
        _fail("capture completion is later than postrun restoration receipt")

    pair_results: list[dict[str, Any]] = []
    for pair_id, members in pair_members.items():
        members.sort(key=lambda row: row["sequence"])
        if len(members) != 2 or members[0]["role"] == members[1]["role"]:
            _fail(f"matched pair {pair_id} is incomplete")
        first, second = members
        active = first if first["role"] == "active" else second
        off = second if active is first else first
        if (active["block"], active["profile"], active["pair_index_in_block"], active["active_first"]) != \
                (off["block"], off["profile"], off["pair_index_in_block"], off["active_first"]):
            _fail(f"matched pair {pair_id} identities differ")
        active_score = active["shape_correlation_to_profile_template"]
        off_score = off["shape_correlation_to_profile_template"]
        active_wrong = [active["shape_correlations_by_profile_template"][str(p)] for p in range(3) if p != active["profile"]]
        pair = {
            "pair_id": pair_id, "block": active["block"], "pair_index_in_block": active["pair_index_in_block"],
            "profile": active["profile"], "active_first": active["active_first"],
            "active_correlation": active_score, "off_correlation": off_score,
            "active_minus_off": active_score - off_score if _is_number(active_score) and _is_number(off_score) else None,
            "active_minus_wrong_profile_max": active_score - max(active_wrong) if _is_number(active_score) and all(_is_number(x) for x in active_wrong) else None,
            "active_correlations_by_profile": active["shape_correlations_by_profile_template"],
            "off_correlations_by_profile": off["shape_correlations_by_profile_template"],
            "first_score": first["shape_correlation_to_profile_template"],
            "second_score": second["shape_correlation_to_profile_template"],
            "active_score": active_score, "off_score": off_score,
            "active_exact_frame_and_crc": active["exact_expected_frame_and_crc"],
            "off_exact_expected_frame_and_crc": off["exact_expected_frame_and_crc"],
            "active_raw_mean": active["raw_scalar"]["mean"], "off_raw_mean": off["raw_scalar"]["mean"],
            "active_raw_rms": active["raw_scalar"]["rms"], "off_raw_rms": off["raw_scalar"]["rms"],
        }
        pair_results.append(pair)
        pair_cells[(active["block"], active["pair_index_in_block"])] = pair
    pair_results.sort(key=lambda row: (row["block"], row["profile"]))
    profile_randomization = _exact_profile_order(pair_cells, plan)
    source_randomization = _exact_source_state(pair_results)
    valid_pairs = sum(_is_number(row["active_minus_off"]) for row in pair_results)
    if valid_pairs != 18 or profile_randomization["status"] != "COMPUTED":
        shape_status = "BLOCKED"
    else:
        shape_status = "PASS" if (
            profile_randomization["statistic_mean_active_profile_margin"] > 0
            and profile_randomization["statistic_mean_active_minus_off_profile_margin"] > 0
            and profile_randomization["p_value_active_profile_margin_one_sided"] <= 0.05
            and profile_randomization["p_value_one_sided"] <= 0.05
        ) else "FAIL"
    by_profile = []
    for profile in range(3):
        rows = [pair for pair in pair_results if pair["profile"] == profile]
        deltas = [pair["active_minus_off"] for pair in rows if _is_number(pair["active_minus_off"])]
        wrong = [pair["active_minus_wrong_profile_max"] for pair in rows if _is_number(pair["active_minus_wrong_profile_max"])]
        med = lambda values: None if not values else sorted(values)[len(values)//2] if len(values) % 2 else (sorted(values)[len(values)//2-1] + sorted(values)[len(values)//2]) / 2
        by_profile.append({
            "profile": profile, "pairs": len(rows),
            "active_exact_frame_and_crc": sum(row["role"] == "active" and row["exact_expected_frame_and_crc"] for row in parsed if row["profile"] == profile),
            "off_exact_expected_frame_and_crc": sum(row["role"] == "off" and row["exact_expected_frame_and_crc"] for row in parsed if row["profile"] == profile),
            "active_minus_off_median": med(deltas),
            "active_minus_wrong_profile_max_median": med(wrong),
        })
    return {
        "schema": ORACLE_SCHEMA,
        "claim_class": "OFFLINE_INDEPENDENT_REPLAY_OF_SUPPLIED_PHYSICAL_CLAIMS",
        "result": "PASS",
        "physical_operations": "NONE",
        "hardware_accessed": False,
        "radio_emission": False,
        "seed_origin_proof_available": False,
        "randomization_interpretation": (
            "the registered 720- and 8,000-assignment spaces are recomputed; exact design-based interpretation "
            "still depends on externally witnessed pre-capture CSPRNG provenance, which this oracle cannot authenticate"
        ),
        "plan_sha256": plan_hash,
        "schedule_sha256": schedule_hash,
        "template_artifact_sha256": _canonical_text_sha256(templates_bytes),
        "capture_interval_utc": {
            "started": capture.get("capture_started_utc"),
            "completed": capture.get("capture_completed_utc"),
        },
        "geometry": {
            "antenna_center_spacing_cm": 31,
            "pcb_edge_gap_cm": 29,
            "station_aliases": {"left": "Board A", "middle": "Board B", "right": "Board C"},
            "antenna_traces_same_direction": True,
            "boards_face": "down",
            "steel_rail_below_cm_approximately": 20,
            "claim_source": "frozen plan metadata; physical placement is not independently observed here",
        },
        "input_counts": {"records": len(parsed), "active": sum(row["role"] == "active" for row in parsed), "off": sum(row["role"] == "off" for row in parsed)},
        "integrity_gate": "PASS",
        "source_state_gate": "PASS",
        "exact_frame_recovery": {
            "interpretation": "fixed header-only fit and one 40-bit decode/CRC check per record; counts are independent of shape scoring",
            "active_exact_frame_and_crc": sum(row["role"] == "active" and row["exact_expected_frame_and_crc"] for row in parsed),
            "active_records": 18,
            "off_exact_expected_frame_and_crc": sum(row["role"] == "off" and row["exact_expected_frame_and_crc"] for row in parsed),
            "off_records": 18,
        },
        "shape_gate": {
            "status": shape_status,
            "criterion": "Both one-sided 720-assignment probabilities <= 0.05 and both observed active and active-minus-off mean margins > 0",
            "valid_matched_pairs": valid_pairs,
            "profile_specificity_randomization": profile_randomization,
            "secondary_source_state_association": source_randomization,
            "by_profile": by_profile,
        },
        "records": parsed,
        "matched_pairs": pair_results,
        "interpretation_limits": [
            "the result verifies supplied byte hashes and repeated claims; it cannot authenticate that physical operations occurred",
            "the 31 cm antenna-centre / 29 cm PCB-gap geometry is frozen plan metadata, not a verified physical placement or causal contrast",
            "the oracle cannot authenticate the pre-capture CSPRNG seed draw, so randomized p-values retain the preregistered provenance limitation",
            "E4 values are unsigned raw register values; this replay does not calibrate RF output, sample cadence, frequency, EIRP, or receiver transfer function",
            "fixed header fit and sample-index shape do not establish generic complex-I/Q semantics",
            "profile templates are fixed external references and holdout captures never train or refit them",
        ],
    }
