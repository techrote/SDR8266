"""Offline finalizer contract for Board C v2 E4 captures.

This module is deliberately pure: it reads only caller-supplied bytes and a
mapping of relative evidence paths to bytes. It never opens a serial port,
reads the filesystem, draws a seed, provisions firmware, captures samples, or
transmits RF. The checked-in Board C plan and deterministic seeded candidate
are rejected; admission of a genuinely frozen plan remains the upstream
adapter's responsibility.

Contract v1 (separate from the legacy Board A receiver finalizer):

* The plan must use schema ``sdr8266-e4-board-c-replication-plan-v2-executable``
  and be explicitly marked ``FROZEN_EXECUTABLE``. The existing plan validator
  checks all 36 schedule rows, the exact A-idle / B-source / C-receiver role
  map, the pinned firmware profiles, and the already confirmed 31 cm antenna
  centre spacing / 29 cm PCB gap / common antenna direction. No geometry is
  reinterpreted here. This finalizer checks that the frozen-plan claims and
  schedule digest are internally consistent; it cannot establish the origin
  of a claimed CSPRNG draw or verify source-code hashes without those source
  bytes. A real run must first pass the upstream executable-plan admission.
* The incomplete capture schema is
  ``sdr8266-e4-board-c-v2-capture-incomplete-v1``. It has a 36-element
  ``records`` list in exact plan order. Each record repeats its schedule row
  fields and contains unique ``raw``, ``sidecar``, ``metadata``, ``cf32``,
  ``cf32_metadata``, ``source_state``, and ``binding`` references of shape
  ``{path, sha256}``,
  plus Board A ``idle_board_pre_info`` and ``idle_board_post_info`` statuses.
  These status objects carry the host-selected ``query_baud`` separately:
  legacy rawburst 0.1.3 may omit serial baud from INFO. If INFO does report
  ``serial_baud`` or ``serial_format``, the finalizer cross-checks them.
  Paths are relative POSIX paths. The evidence mapping must contain exactly
  those files; hashes are lower-case SHA-256 over the exact supplied bytes.
* Raw E4 bytes are exactly 1024 little-endian uint32 values (4096 bytes), and
  paired CF32 bytes are exactly 4096 complex little-endian float32 samples.
  CF32 values must be finite. The sidecar and metadata bind both files and
  their schedule row, and declare the frozen Board C receiver settings:
  IQ_EST 0.1.10, channel 1, 4096 requested and received IQ samples, decimation
  16, estimator window 11, fixed ``sp8esa-rf0-vga0`` readback 0/0, PLL offset
  0, and 1024 E4 values at IQ stride 4. These are file-identity and settings
  checks; they do not interpret E4 or CF32 as calibrated RF amplitude or prove
  an absolute RF sample clock.
* Each source-state file is a plan-bound Board B 0.1.16 readback. An active row
  must show exactly one START, one completed expected frame, the natural
  frame-complete stop within the 1400 ms gate plus 250 ms UART and 100 ms
  read-window allowance, no ESTOP, and final firmware-reported radio-off with
  TX window zero and shutdown checks passed. Any ESTOP recovery, missing
  completion, or absent final off readback invalidates the schedule. An off
  row must contain no ARM/START/control block and must show source off before
  and after capture.
* Session schema ``sdr8266-e4-board-c-v2-session-v1`` contains three
  plan-bound device-state receipts: ``preflight`` (original images before
  installation), ``runtime_preflight`` (A idle, B source, C receiver, all
  radio-off before capture), and ``postrun`` (all exact original images
  restored and read back, all radios off). Runtime preflight is hash-bound in
  the capture manifest. Preflight and postrun receipt times must bracket every
  row. The finalizer does not perform restoration; it only validates the
  supplied postrun receipt.
* Failure returns an explicit ``INCOMPLETE`` or ``FAIL`` receipt with
  ``replay_ready: false``, input hashes when available, a failure reason, and
  a compact partial-status summary. It does not discard or rewrite the input
  artifacts. Success means only that this supplied evidence set is internally
  bound and complete enough for downstream offline replay; it is not RF
  calibration, independent RF measurement, or a claim that the finalizer
  performed any physical operation.

No evidence produced by this module is an instruction to execute physical
operations. The complete v2 toolchain and a separately frozen method must be
reviewed before any future acquisition.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Mapping

from .e4_board_c_v2_plan import (
    E4BoardCPlanError,
    _compact_json_sha256,
    _validate_roles_and_profiles,
    _validate_schedule,
)


PLAN_SCHEMA = "sdr8266-e4-board-c-replication-plan-v2-executable"
CAPTURE_SCHEMA = "sdr8266-e4-board-c-v2-capture-incomplete-v1"
SESSION_SCHEMA = "sdr8266-e4-board-c-v2-session-v1"
DEVICE_STATE_SCHEMA = "sdr8266-e4-board-c-v2-device-state-v1"
SIDECAR_SCHEMA = "sdr8266-e4-board-c-v2-capture-sidecar-v1"
SOURCE_STATE_SCHEMA = "sdr8266-e4-board-c-v2-row-source-state-v1"
BINDING_SCHEMA = "sdr8266-e4-board-c-v2-capture-binding-v1"
FINAL_SCHEMA = "sdr8266-e4-board-c-v2-captures-final-v1"
FAILURE_SCHEMA = "sdr8266-e4-board-c-v2-finalizer-result-v1"

BOARD_ORDER = ("Board A", "Board B", "Board C")
EXPECTED_ROLES = {"Board A": "idle", "Board B": "source", "Board C": "receiver"}
EXPECTED_RECEIVER_SETTINGS = {
    "device_alias": "Board C",
    "channel": 1,
    "requested_samples": 4096,
    "received_samples": 4096,
    "sample_decimation": 16,
    "window_k": 11,
    "receiver_prepared_before_capture": True,
    "receiver_prepare_pll_offset_units": 0,
}
EXPECTED_E4 = {
    "sample_count": 1024,
    "sample_stride": 4,
}
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$")


class E4BoardCV2FinalizerError(ValueError):
    """A malformed, incomplete, or inconsistent evidence set."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise E4BoardCV2FinalizerError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise E4BoardCV2FinalizerError(f"non-finite JSON number is not permitted: {value}")


def _parse_finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise E4BoardCV2FinalizerError(f"non-finite JSON number is not permitted: {value}")
    return parsed


def _parse_json(data: bytes, label: str) -> dict[str, Any]:
    if type(data) is not bytes:
        raise E4BoardCV2FinalizerError(f"{label} must be supplied as bytes")
    try:
        value = json.loads(
            data.decode("utf-8", errors="strict"),
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_nonfinite,
            parse_float=_parse_finite_float,
        )
    except E4BoardCV2FinalizerError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise E4BoardCV2FinalizerError(f"{label} is not strict UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise E4BoardCV2FinalizerError(f"{label} root must be an object")
    return value


def _valid_sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _HASH_RE.fullmatch(value):
        raise E4BoardCV2FinalizerError(f"{label} must be lower-case 64-digit SHA-256")
    return value


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(float(value))


def _response_fields(line: Any, prefix: str, base_fields: Mapping[str, str], label: str) -> dict[str, str]:
    """Parse unique key/value tokens after an exact firmware response prefix."""
    if (not isinstance(line, str) or not line.isascii()
            or line != " ".join(line.split())
            or not line.startswith(prefix + " ")):
        raise E4BoardCV2FinalizerError(f"{label} does not have the exact response prefix")
    fields = dict(base_fields)
    for token in line[len(prefix):].split():
        key, separator, value = token.partition("=")
        if (not separator or not key or not value
                or re.fullmatch(r"[a-z][a-z0-9_]*", key) is None
                or key in fields):
            raise E4BoardCV2FinalizerError(f"{label} contains a malformed or duplicate response field")
        fields[key] = value
    return fields


def _utc(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not _UTC_RE.fullmatch(value):
        raise E4BoardCV2FinalizerError(f"{label} must be canonical UTC ISO-8601 ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise E4BoardCV2FinalizerError(f"{label} is not a valid UTC timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise E4BoardCV2FinalizerError(f"{label} must be UTC")
    return parsed


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise E4BoardCV2FinalizerError(f"{label} must be an object")
    return value


def _same_row_fields(actual: Mapping[str, Any], planned: Mapping[str, Any], label: str) -> None:
    for field in (
        "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
        "profile", "role", "active_first", "expected_frame_hex",
    ):
        if (type(actual.get(field)) is not type(planned.get(field))
                or actual.get(field) != planned.get(field)):
            raise E4BoardCV2FinalizerError(f"{label} {field} differs from the frozen schedule")


def _validate_executable_plan(plan_bytes: bytes) -> tuple[dict[str, Any], str, str]:
    plan = _parse_json(plan_bytes, "executable plan")
    plan_hash = _sha256(plan_bytes)
    if (plan.get("schema") != PLAN_SCHEMA
            or plan.get("draft_status") != "FROZEN_EXECUTABLE"
            or plan.get("claim_class") != "FROZEN_EXECUTABLE_PLAN"):
        raise E4BoardCV2FinalizerError("plan is not an explicitly frozen executable artifact")
    enforcement = _object(plan.get("draft_enforcement"), "plan draft_enforcement")
    if enforcement.get("physical_execution_permitted_from_this_artifact") is not True:
        raise E4BoardCV2FinalizerError("frozen plan does not carry its required execution-permitted marker")
    provenance = _object(plan.get("execution_seed_provenance"), "execution_seed_provenance")
    seed = plan.get("seed")
    if (provenance.get("status") != "HOST_CSPRNG_SEED_RECORDED"
            or type(seed) is not int or not (1 <= seed <= 0xFFFFFFFF)
            or provenance.get("accepted_seed") != seed):
        raise E4BoardCV2FinalizerError("frozen plan lacks internally consistent recorded-seed claims")
    frozen_inputs = _object(plan.get("frozen_inputs"), "frozen_inputs")
    for field in ("method_sha256", "generator_sha256", "template_sha256", "schedule_sha256"):
        _valid_sha(frozen_inputs.get(field), f"frozen_inputs.{field}")
    schedule = plan.get("schedule")
    if not isinstance(schedule, list) or len(schedule) != 36:
        raise E4BoardCV2FinalizerError("frozen plan must contain exactly 36 schedule rows")
    schedule_hash = _valid_sha(plan.get("schedule_sha256"), "plan.schedule_sha256")
    if schedule_hash != _compact_json_sha256(schedule):
        raise E4BoardCV2FinalizerError("frozen plan schedule digest does not match its rows")
    if frozen_inputs.get("schedule_sha256") != schedule_hash:
        raise E4BoardCV2FinalizerError("frozen_inputs schedule digest does not match the schedule")
    try:
        _validate_roles_and_profiles(plan)
        _validate_schedule(plan)
    except (E4BoardCPlanError, KeyError, TypeError, ValueError) as exc:
        raise E4BoardCV2FinalizerError("frozen plan failed role/profile/schedule validation") from exc
    return plan, plan_hash, schedule_hash


def _board_state_matches(
    state: Any,
    alias: str,
    profile: Mapping[str, Any],
    *,
    require_image: bool,
    label: str,
) -> dict[str, Any]:
    board = _object(state, label)
    required = {
        "device_alias": alias,
        "chip": "ESP8266EX",
        "flash_bytes": 4 * 1024 * 1024,
        "firmware": profile.get("firmware"),
        "version": profile.get("version"),
        "cpu_mhz": profile.get("cpu_mhz"),
        "serial_baud": profile.get("serial_baud"),
        "radio": "off",
    }
    for field, expected in required.items():
        actual = board.get(field)
        if type(actual) is not type(expected) or actual != expected:
            raise E4BoardCV2FinalizerError(f"{label} {field} does not match the required {alias} profile/off state")
    if require_image and _valid_sha(board.get("app_image_sha256"), f"{label}.app_image_sha256") != profile.get("app_image_sha256"):
        raise E4BoardCV2FinalizerError(f"{label} application image is not the exact pinned image")
    return board


def _tx_off(info: Any, label: str, *, version: str) -> dict[str, Any]:
    source = _object(info, label)
    checks = {
        "chip": "ESP8266EX",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": version,
        "radio": "off",
        "tx_window_ms": 0,
        "shutdown_checks_passed": True,
        "tone_gate_off_readback": True,
        "pbus_teardown_ok": True,
        "manual_mode_off_readback": True,
        "wifi_off_readback": True,
        "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }
    for field, expected in checks.items():
        actual = source.get(field)
        if type(actual) is not type(expected) or actual != expected:
            raise E4BoardCV2FinalizerError(f"{label} does not verify Board B safe radio-off ({field})")
    return source


def _validate_device_receipt(
    receipt: Any,
    phase: str,
    plan: Mapping[str, Any],
    plan_hash: str,
) -> tuple[dict[str, Any], datetime]:
    document = _object(receipt, f"{phase} device-state receipt")
    if (document.get("schema") != DEVICE_STATE_SCHEMA
            or document.get("claim_class") != "PHYSICAL"
            or document.get("result") != "PASS"
            or document.get("phase") != phase
            or document.get("plan_sha256") != plan_hash
            or document.get("all_radios_off_verified") is not True):
        raise E4BoardCV2FinalizerError(f"{phase} device-state receipt is not a plan-bound all-off PASS")
    created = _utc(document.get("created_utc"), f"{phase} device-state created_utc")
    boards = _object(document.get("boards"), f"{phase} boards")
    if set(boards) != set(BOARD_ORDER):
        raise E4BoardCV2FinalizerError(f"{phase} receipt must identify Board A, Board B and Board C exactly once")
    profiles = plan["role_profiles"]
    for alias in BOARD_ORDER:
        profile_phase = "session" if phase == "runtime_preflight" else "original"
        board = _board_state_matches(
            boards[alias], alias, profiles[alias][profile_phase],
            require_image=True, label=f"{phase} {alias}",
        )
        if alias == "Board B":
            _tx_off(board, f"{phase} Board B", version=profiles[alias][profile_phase]["version"])
    return document, created


def _validate_session(
    session_bytes: bytes,
    plan: Mapping[str, Any],
    plan_hash: str,
) -> tuple[dict[str, Any], datetime, datetime, datetime, str]:
    session_doc = _parse_json(session_bytes, "completed v2 session")
    if (session_doc.get("schema") != SESSION_SCHEMA
            or session_doc.get("claim_class") != "PHYSICAL"
            or session_doc.get("result") != "PASS"
            or session_doc.get("plan_sha256") != plan_hash
            or session_doc.get("receiver_board") != "Board C"
            or session_doc.get("source_board") != "Board B"
            or session_doc.get("idle_board") != "Board A"
            or session_doc.get("identities_verified") is not True
            or session_doc.get("all_radios_off_verified") is not True
            or session_doc.get("original_images_restored_and_read_back") is not True):
        raise E4BoardCV2FinalizerError("completed session receipt does not prove v2 roles, restoration, and all-off state")
    preflight, pre_time = _validate_device_receipt(
        session_doc.get("preflight"), "preflight", plan, plan_hash,
    )
    runtime, runtime_time = _validate_device_receipt(
        session_doc.get("runtime_preflight"), "runtime_preflight", plan, plan_hash,
    )
    postrun, post_time = _validate_device_receipt(
        session_doc.get("postrun"), "postrun", plan, plan_hash,
    )
    if not (pre_time < runtime_time < post_time):
        raise E4BoardCV2FinalizerError("original preflight, runtime preflight and postrun timestamps are not ordered")
    for alias in BOARD_ORDER:
        original = plan["role_profiles"][alias]["original"]
        pre_board = preflight["boards"][alias]
        post_board = postrun["boards"][alias]
        for board, phase in ((pre_board, "preflight"), (post_board, "postrun")):
            _board_state_matches(
                board, alias, original, require_image=True,
                label=f"{phase} original {alias}",
            )
        for field in ("app_image_sha256", "firmware", "version", "cpu_mhz", "serial_baud"):
            if pre_board.get(field) != post_board.get(field):
                raise E4BoardCV2FinalizerError(f"Board {alias} original {field} differs after restoration")
    return session_doc, pre_time, runtime_time, post_time, _compact_json_sha256(runtime)


def _safe_relative_path(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        raise E4BoardCV2FinalizerError(f"{label} must be a relative POSIX evidence path")
    path = PurePosixPath(value)
    if (path.is_absolute() or not path.parts
            or any(part in {"", ".", ".."} for part in path.parts)
            or path.as_posix() != value):
        raise E4BoardCV2FinalizerError(f"{label} must be a normalized relative POSIX evidence path")
    return value


def _verify_reference(
    reference: Any,
    label: str,
    evidence_files: Mapping[str, bytes],
    used_paths: set[str],
    used_hashes: set[str],
) -> tuple[dict[str, str], bytes]:
    ref = _object(reference, label)
    path = _safe_relative_path(ref.get("path"), f"{label}.path")
    digest = _valid_sha(ref.get("sha256"), f"{label}.sha256")
    if path in used_paths:
        raise E4BoardCV2FinalizerError(f"duplicate evidence reference path: {path}")
    if digest in used_hashes:
        raise E4BoardCV2FinalizerError(f"duplicate evidence content hash: {digest}")
    used_paths.add(path)
    used_hashes.add(digest)
    if path not in evidence_files:
        raise E4BoardCV2FinalizerError(f"referenced evidence file is missing: {path}")
    data = evidence_files[path]
    if type(data) is not bytes:
        raise E4BoardCV2FinalizerError(f"evidence file is not supplied as bytes: {path}")
    if _sha256(data) != digest:
        raise E4BoardCV2FinalizerError(f"evidence digest mismatch: {path}")
    return {"path": path, "sha256": digest}, data


def _status_board_info(value: Any, alias: str, plan: Mapping[str, Any], label: str) -> datetime:
    status = _object(value, label)
    if (status.get("result") != "PASS"
            or status.get("claim_class") != "PHYSICAL"
            or status.get("device_alias") != alias
            or status.get("action") != "status"
            or status.get("radio_off_verified") is not True):
        raise E4BoardCV2FinalizerError(f"{label} does not verify {alias} radio off")
    info = _object(status.get("firmware"), f"{label}.firmware")
    profile = plan["role_profiles"][alias]["session"]
    expected = {
        "chip": "ESP8266EX", "firmware": profile["firmware"],
        "version": profile["version"], "cpu_mhz": profile["cpu_mhz"],
        "radio": "off", "flash_bytes": 4 * 1024 * 1024,
    }
    for field, wanted in expected.items():
        actual = info.get(field)
        if type(actual) is not type(wanted) or actual != wanted:
            raise E4BoardCV2FinalizerError(f"{label}.firmware {field} differs from {alias} idle profile")
    if (type(status.get("query_baud")) is not int
            or status.get("query_baud") != profile["serial_baud"]):
        raise E4BoardCV2FinalizerError(f"{label} host query baud differs from {alias} idle profile")
    if "serial_baud" in info and (
            type(info["serial_baud"]) is not int
            or info["serial_baud"] != profile["serial_baud"]):
        raise E4BoardCV2FinalizerError(f"{label}.firmware serial_baud differs from {alias} idle profile")
    if "serial_format" in info and info["serial_format"] != "8N1":
        raise E4BoardCV2FinalizerError(f"{label}.firmware serial_format differs from the rawburst 8N1 profile")
    return _utc(status.get("created_utc"), f"{label}.created_utc")


def _validate_source_state(
    source: dict[str, Any],
    planned: Mapping[str, Any],
    plan: Mapping[str, Any],
    plan_hash: str,
    label: str,
) -> tuple[dict[str, Any] | None, datetime]:
    active = planned["role"] == "active"
    expected_phase = "post_active" if active else "off_capture"
    if (source.get("schema") != SOURCE_STATE_SCHEMA
            or source.get("claim_class") != "PHYSICAL"
            or source.get("result") != "PASS"
            or source.get("plan_sha256") != plan_hash
            or source.get("device_alias") != "Board B"
            or source.get("capture_id") != planned["capture_id"]
            or type(source.get("sequence")) is not int
            or source.get("sequence") != planned["sequence"]
            or source.get("role") != planned["role"]
            or source.get("phase") != expected_phase):
        raise E4BoardCV2FinalizerError(f"{label} is not a plan-bound Board B source-state PASS")
    created = _utc(source.get("created_utc"), f"{label}.created_utc")
    session_profile = plan["role_profiles"]["Board B"]["session"]
    pre_info = _tx_off(source.get("pre_info"), f"{label}.pre_info", version=session_profile["version"])
    post_info = _tx_off(source.get("post_info"), f"{label}.post_info", version=session_profile["version"])
    if not isinstance(source.get("command_trace"), list) or not all(isinstance(line, str) for line in source["command_trace"]):
        raise E4BoardCV2FinalizerError(f"{label}.command_trace must be a list of strings")
    trace = source["command_trace"]
    control = source.get("transmission_control")
    if active:
        control = _object(control, f"{label}.transmission_control")
        configuration = _object(control.get("configuration"), f"{label}.transmission_control.configuration")
        expected_configuration = {
            "frame_profile_id": planned["profile"],
            "frame_hex": planned["expected_frame_hex"],
            "center_frequency_hz": 2_412_000_000,
            "apwr_code": 32,
            "frame_modulation": "ASK",
            "ask_mark": 32,
            "ask_space": 63,
            "tone_code": 0,
            "space_is_attenuated_carrier": True,
            "symbol_rate_bps": 100.0 / 3.0,
            "frame_duration_s": 1.2,
            "hard_gate_deadline_ms": 1400,
        }
        for field, expected in expected_configuration.items():
            value = configuration.get(field)
            if field == "symbol_rate_bps":
                if not _is_number(value) or abs(float(value) - expected) > 1e-6:
                    raise E4BoardCV2FinalizerError(f"{label} source symbol rate differs from the fixed protocol")
            elif type(value) is not type(expected) or value != expected:
                raise E4BoardCV2FinalizerError(f"{label} source configuration {field} differs from the fixed protocol")
        wait_timeout = control.get("host_natural_stop_wait_timeout_s")
        max_stop_wait = 1.400 + 0.250 + 0.100
        stop_line = control.get("frame_stop_response")
        start_command = control.get("start_command")
        start_fields = _response_fields(
            control.get("start_response"),
            "TX_STARTING mode=fixed-ask-frame",
            {"mode": "fixed-ask-frame"},
            f"{label}.transmission_control.start_response",
        )
        expected_start_fields = {
            "mode": "fixed-ask-frame",
            "frame_profile_id": str(planned["profile"]),
            "frame_hex": planned["expected_frame_hex"],
            "bits": "40",
            "symbol_ms": "30",
            "ask_mark": "32",
            "ask_space": "63",
            "space_gate": "on",
            "gate": "ASK",
            "max_symbol_lateness_us": "500",
            "sdk_timer_gate_deadline_ms": "1400",
            "channel": "1",
            "center_mhz": "2412",
            "tone_k": "0",
            "apwr_code": "32",
            "analog_scale_return_code": "32",
            "measured_rf_power": "false",
        }
        if start_fields != expected_start_fields:
            raise E4BoardCV2FinalizerError(f"{label} start response fields differ from the fixed ASK protocol")
        stop_fields = _response_fields(
            stop_line,
            "TX_STOPPED reason=frame-complete",
            {"reason": "frame-complete"},
            f"{label}.transmission_control.frame_stop_response",
        )
        expected_stop_fields = {
            "reason": "frame-complete",
            "radio": "off",
            "shutdown_checks_passed": "1",
            "gate_off_readback": "1",
            "pbus_teardown_ok": "1",
            "manual_mode_off_readback": "1",
            "wifi_off_readback": "1",
            "tx_clock_disable_issued": "1",
            "tx_clock_readback": "false",
            "previous_active": "1",
            "previous_gate_active": "1",
            "tx_mode": "fixed-ask-frame",
            "frame_profile_id": str(planned["profile"]),
            "frame_bits_started": "40",
            "frame_symbol_updates": "39",
            "pilot_pattern_bits": "none",
            "long_code_pilot_bits": "none",
            "long_code_pilot_symbols": "0",
            "previous_pll_offset_units": "0",
            "pll_offset_center_restore_issued": "0",
        }
        lateness = stop_fields.get("frame_max_symbol_lateness_us", "")
        if (set(stop_fields) != (set(expected_stop_fields) | {"frame_max_symbol_lateness_us"})
                or any(stop_fields.get(field) != expected for field, expected in expected_stop_fields.items())
                or re.fullmatch(r"(?:0|[1-9][0-9]*)", lateness) is None
                or int(lateness) > 500):
            raise E4BoardCV2FinalizerError(
                f"{label} natural-stop response does not prove the complete fixed ASK frame and safe-off contract"
            )
        expected_start_command = (
            "TX START ASK_LEVEL_FRAME" if planned["profile"] == 0
            else f"TX START ASK_LEVEL_FRAME PROFILE {planned['profile']}"
        )
        expected_trace = [
            "INFO", "TX ARM LOW_POWER_ISM_2412", expected_start_command,
            "RX " + stop_line, "INFO",
        ]
        if (control.get("device_alias") != "Board B"
                or control.get("firmware") != pre_info
                or control.get("arm_command_sent") is not True
                or control.get("arm_response") != (
                    "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
                    "arm_ms=5000 radio=armed"
                )
                or start_command != expected_start_command
                or control.get("start_command_sent") is not True
                or control.get("start_verified") is not True
                or control.get("frame_complete_verified") is not True
                or control.get("stop_verified") is not True
                or control.get("estop_command_sent") is not False
                or control.get("final_info") != post_info
                or not _is_number(wait_timeout)
                or float(wait_timeout) <= 0
                or float(wait_timeout) > max_stop_wait + 1e-9
                or source.get("tx_start_count") != 1
                or source.get("start_command_sent") is not True
                or source.get("start_verified") is not True
                or source.get("frame_complete_verified") is not True
                or source.get("stop_verified") is not True
                or source.get("estop_command_sent") is not False
                or type(source.get("tx_start_count")) is not int
                or type(source.get("frame_profile_id")) is not int
                or source.get("frame_profile_id") != planned["profile"]
                or source.get("frame_hex") != planned["expected_frame_hex"]
                or trace != expected_trace):
            raise E4BoardCV2FinalizerError(f"{label} lacks a single completed frame, natural stop and final source-off readback")
        return control, created
    if (control is not None
            or trace != ["INFO", "INFO"]
            or type(source.get("tx_start_count")) is not int
            or source.get("tx_start_count") != 0
            or source.get("start_command_sent") is not False
            or source.get("start_verified") is not False
            or source.get("frame_complete_verified") is not False
            or source.get("stop_verified") is not True
            or source.get("estop_command_sent") is not False
            or source.get("frame_profile_id") is not None
            or source.get("frame_hex") is not None):
        raise E4BoardCV2FinalizerError(f"{label} off row contains source transmission activity or lacks off checks")
    return None, created


def _validate_sidecar_and_metadata(
    sidecar: dict[str, Any],
    metadata: dict[str, Any],
    cf32_metadata: dict[str, Any],
    cf32_bytes: bytes,
    planned: Mapping[str, Any],
    raw_ref: Mapping[str, str],
    sidecar_ref: Mapping[str, str],
    metadata_ref: Mapping[str, str],
    cf32_ref: Mapping[str, str],
    cf32_metadata_ref: Mapping[str, str],
    source_control: dict[str, Any] | None,
    label: str,
) -> None:
    if (sidecar.get("schema") != SIDECAR_SCHEMA
            or sidecar.get("result") != "PASS"
            or sidecar.get("claim_class") != "PHYSICAL"
            or sidecar.get("device_alias") != "Board C"):
        raise E4BoardCV2FinalizerError(f"{label} is not a Board C v2 capture sidecar PASS")
    for field, expected in EXPECTED_RECEIVER_SETTINGS.items():
        actual = sidecar.get(field)
        if type(actual) is not type(expected) or actual != expected:
            raise E4BoardCV2FinalizerError(f"{label} {field} differs from the fixed receiver profile")
    if (sidecar.get("transmitter_state_verified_off") is not True
            or sidecar.get("transmission_control") != source_control):
        raise E4BoardCV2FinalizerError(f"{label} does not bind source-off and the row's TX control")
    firmware = _object(sidecar.get("firmware"), f"{label}.firmware")
    expected_firmware = {
        "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest",
        "version": "0.1.10", "radio": "off",
        "rx_gain_capture_profile": "sp8esa-rf0-vga0",
        "rx_gain_capture_rf": 0, "rx_gain_capture_vga": 0,
        "rx_pll_offset_units": 0,
    }
    for field, expected in expected_firmware.items():
        actual = firmware.get(field)
        if type(actual) is not type(expected) or actual != expected:
            raise E4BoardCV2FinalizerError(f"{label}.firmware {field} differs from the fixed receiver state")
    preparation = _object(sidecar.get("receiver_preparation"), f"{label}.receiver_preparation")
    if (preparation.get("readback_verified") is not True
            or preparation.get("gain_profile") != "sp8esa-rf0-vga0"
            or type(preparation.get("rf_gain_code")) is not int
            or preparation.get("rf_gain_code") != 0
            or type(preparation.get("vga_gain_code")) is not int
            or preparation.get("vga_gain_code") != 0):
        raise E4BoardCV2FinalizerError(f"{label} receiver gain preparation lacks fixed 0/0 readback")
    e4 = _object(sidecar.get("e4_series"), f"{label}.e4_series")
    raw_path = PurePosixPath(raw_ref["path"])
    sidecar_path = PurePosixPath(sidecar_ref["path"])
    meta_path = PurePosixPath(metadata_ref["path"])
    cf32_path = PurePosixPath(cf32_ref["path"])
    cf32_meta_path = PurePosixPath(cf32_metadata_ref["path"])
    if any(path.parent != raw_path.parent for path in (
            meta_path, sidecar_path, cf32_path, cf32_meta_path)):
        raise E4BoardCV2FinalizerError(f"{label} E4, CF32, sidecar and metadata files are not siblings")
    if (e4.get("raw_file") != raw_path.name
            or e4.get("raw_sha256") != raw_ref["sha256"]
            or e4.get("metadata_file") != meta_path.name
            or e4.get("metadata_sha256") != metadata_ref["sha256"]
            or e4.get("paired_iq_file") != cf32_path.name
            or type(e4.get("sample_count")) is not int
            or e4.get("sample_count") != EXPECTED_E4["sample_count"]
            or type(e4.get("sample_stride")) is not int
            or e4.get("sample_stride") != EXPECTED_E4["sample_stride"]
            or not _is_number(e4.get("sample_rate_hz_derived"))
            or float(e4["sample_rate_hz_derived"]) <= 0):
        raise E4BoardCV2FinalizerError(f"{label} E4 series binding differs from raw/metadata evidence")
    fixed_metadata = {
        "format": "SDR8266-E4U32-v1",
        "endianness": "little",
        "register": "0x600005E4",
        "raw_file": raw_path.name,
        "raw_sha256": raw_ref["sha256"],
        "sample_count": 1024,
        "iq_sample_stride": 4,
        "sample_decimation": 16,
        "estimator_window_k": 11,
        "paired_iq_file": cf32_path.name,
    }
    if any(type(metadata.get(field)) is not type(expected)
           or metadata.get(field) != expected for field, expected in fixed_metadata.items()
           ):
        raise E4BoardCV2FinalizerError(f"{label} metadata identity differs from raw E4 and fixed acquisition settings")
    if (not _is_number(metadata.get("e4_sample_rate_hz_derived"))
            or float(metadata["e4_sample_rate_hz_derived"]) <= 0
            or abs(float(metadata["e4_sample_rate_hz_derived"])
                   - float(e4["sample_rate_hz_derived"])) > 1e-9):
        raise E4BoardCV2FinalizerError(f"{label} metadata does not match raw E4 and fixed acquisition settings")

    cf32_sidecar_fields = {
        "metadata_file": cf32_meta_path.name,
        "metadata_sha256": cf32_metadata_ref["sha256"],
        "complex_file": cf32_path.name,
        "complex_sha256": cf32_ref["sha256"],
        "complex_metadata_file": cf32_meta_path.name,
        "complex_metadata_sha256": cf32_metadata_ref["sha256"],
    }
    if any(type(sidecar.get(field)) is not type(expected)
           or sidecar.get(field) != expected for field, expected in cf32_sidecar_fields.items()):
        raise E4BoardCV2FinalizerError(f"{label} sidecar does not bind the paired CF32 artifacts")

    cf32_fixed_metadata = {
        "format": "complex-f32-le-interleaved-iq",
        "claim_class": "PHYSICAL",
        "device_alias": "Board C",
        "sample_count": 4096,
        "iq_order": "I,Q",
        "scale": "dimensionless linear; not calibrated RF amplitude",
        "capture_mode": "physical-rx-finite-iq-estimator",
        "estimator_channel": 1,
        "estimator_window_k": 11,
        "sample_decimation": 16,
        "requested_pll_offset_units": 0,
        "receiver_prepare_pll_offset_units": 0,
    }
    if any(type(cf32_metadata.get(field)) is not type(expected)
           or cf32_metadata.get(field) != expected
           for field, expected in cf32_fixed_metadata.items()):
        raise E4BoardCV2FinalizerError(f"{label} CF32 metadata differs from the fixed IQ_EST capture contract")
    expected_holdout = {
        field: planned[field] for field in (
            "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
            "profile", "role", "active_first", "expected_frame_hex",
        )
    }
    if cf32_metadata.get("e4_holdout") != expected_holdout:
        raise E4BoardCV2FinalizerError(f"{label} CF32 metadata does not bind its schedule row")
    if len(cf32_bytes) != 4096 * 2 * 4:
        raise E4BoardCV2FinalizerError(f"{label} CF32 raw file must contain exactly 4096 complex float32 samples")
    for (value,) in struct.iter_unpack("<f", cf32_bytes):
        if not math.isfinite(value):
            raise E4BoardCV2FinalizerError(f"{label} CF32 raw file contains a non-finite float32 sample")
    cf32_rate = cf32_metadata.get("sample_rate_hz")
    e4_rate = e4.get("sample_rate_hz_derived")
    if (not _is_number(cf32_rate) or float(cf32_rate) <= 0
            or not _is_number(e4_rate) or float(e4_rate) <= 0
            or abs(float(cf32_rate) / 4.0 - float(e4_rate))
            > max(1e-9, abs(float(e4_rate)) * 1e-9)):
        raise E4BoardCV2FinalizerError(f"{label} CF32 cadence does not match the fixed E4 stride")


def _validate_binding(
    binding: dict[str, Any],
    planned: Mapping[str, Any],
    plan_hash: str,
    schedule_hash: str,
    refs: Mapping[str, Mapping[str, str]],
    label: str,
) -> tuple[datetime, datetime]:
    if (binding.get("schema") != BINDING_SCHEMA
            or binding.get("claim_class") != "PHYSICAL"
            or binding.get("result") != "PASS"
            or binding.get("plan_sha256") != plan_hash
            or binding.get("schedule_sha256") != schedule_hash
            or binding.get("receiver_alias") != "Board C"
            or binding.get("source_alias") != "Board B"
            or binding.get("idle_alias") != "Board A"):
        raise E4BoardCV2FinalizerError(f"{label} does not bind the frozen plan and A/B/C roles")
    _same_row_fields(binding, planned, label)
    for field in ("raw", "sidecar", "metadata", "cf32", "cf32_metadata", "source_state"):
        if binding.get(field) != refs[field]:
            raise E4BoardCV2FinalizerError(f"{label} does not bind the exact {field} reference")
    started = _utc(binding.get("started_utc"), f"{label}.started_utc")
    completed = _utc(binding.get("completed_utc"), f"{label}.completed_utc")
    if completed < started:
        raise E4BoardCV2FinalizerError(f"{label} completion precedes its start")
    return started, completed


def _partial_status(capture: Any) -> dict[str, Any] | None:
    if not isinstance(capture, dict):
        return None
    records = capture.get("records")
    return {
        "capture_result": capture.get("result"),
        "capture_complete": capture.get("capture_complete"),
        "planned_rows": capture.get("planned_rows"),
        "completed_rows": capture.get("completed_rows"),
        "records_present": len(records) if isinstance(records, list) else None,
        "failure": capture.get("failure"),
    }


def _failure_result(
    error: Exception,
    *,
    plan_bytes: Any,
    capture_bytes: Any,
    session_bytes: Any,
    capture_doc: Any = None,
    incomplete: bool = False,
) -> dict[str, Any]:
    hashes: dict[str, str] = {}
    for label, value in (("plan", plan_bytes), ("capture_manifest", capture_bytes), ("session", session_bytes)):
        if type(value) is bytes:
            hashes[label + "_sha256"] = _sha256(value)
    status = _partial_status(capture_doc)
    return {
        "schema": FAILURE_SCHEMA,
        "claim_class": "OFFLINE_EVIDENCE_VALIDATION",
        "result": "INCOMPLETE" if incomplete else "FAIL",
        "replay_ready": False,
        "physical_operations": "NONE",
        "physical_execution_permitted": False,
        "radio_emission": False,
        "input_hashes": hashes,
        "partial_status": status,
        "failure": {"type": type(error).__name__, "message": str(error)},
    }


def finalize_e4_board_c_v2(
    plan_bytes: bytes,
    capture_manifest_bytes: bytes,
    session_bytes: bytes,
    evidence_files: Mapping[str, bytes],
    *,
    physical_evidence_bundle: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate a completed offline evidence set and return a finalizer receipt.

    The only filesystem use is a fresh temporary root containing the exact
    caller-supplied prepare/restore terminal and journal bytes, which are
    replayed internally. No caller-supplied PASS replay receipt can substitute
    for those bytes. No live device access occurs. Invalid or incomplete inputs
    return a receipt with ``replay_ready`` set to false.

    ``physical_evidence_bundle`` is mandatory for PASS. It must contain the
    raw seed receipt, explicit three-board port map, exact prepare/restore
    terminal and journal bytes, and the three raw device-state receipts.
    """
    capture_doc: Any = None
    incomplete = False
    try:
        if not isinstance(evidence_files, Mapping):
            raise E4BoardCV2FinalizerError("evidence_files must be a mapping of relative paths to bytes")
        if any(not isinstance(path, str) or type(data) is not bytes
               for path, data in evidence_files.items()):
            raise E4BoardCV2FinalizerError("evidence mapping keys must be paths and values must be bytes")
        plan, plan_hash, schedule_hash = _validate_executable_plan(plan_bytes)
        capture_doc = _parse_json(capture_manifest_bytes, "incomplete capture manifest")
        if (capture_doc.get("schema") != CAPTURE_SCHEMA
                or capture_doc.get("claim_class") != "PHYSICAL"
                or capture_doc.get("plan_sha256") != plan_hash
                or capture_doc.get("schedule_sha256") != schedule_hash
                or capture_doc.get("replay_ready") is not False):
            raise E4BoardCV2FinalizerError("capture manifest is not bound to the frozen v2 plan")
        rows = capture_doc.get("records")
        if not isinstance(rows, list):
            raise E4BoardCV2FinalizerError("capture manifest records must be an array")
        if (capture_doc.get("result") != "CAPTURE_COMPLETE_RESTORATION_PENDING"
                or capture_doc.get("capture_complete") is not True
                or capture_doc.get("planned_rows") != 36
                or capture_doc.get("completed_rows") != 36
                or len(rows) != 36):
            incomplete = True
            raise E4BoardCV2FinalizerError("capture manifest is partial or did not complete all 36 rows")
        if capture_doc.get("failure") not in (None, {}):
            raise E4BoardCV2FinalizerError("capture manifest records a failure")
        if not isinstance(physical_evidence_bundle, Mapping):
            raise E4BoardCV2FinalizerError(
                "completed session requires raw seed, port, prepare/restore, and device-state evidence",
            )
        required_bundle_fields = {
            "seed_receipt_bytes", "ports_by_board", "transaction_evidence_files",
            "prepare_terminal_path", "restore_terminal_path",
            "preflight_receipt_bytes", "runtime_preflight_receipt_bytes",
            "postrun_receipt_bytes",
        }
        if set(physical_evidence_bundle) != required_bundle_fields:
            raise E4BoardCV2FinalizerError(
                "physical evidence bundle field set differs from the reviewed bundle contract",
            )
        session_doc_for_bundle = _parse_json(session_bytes, "completed v2 session")
        from . import e4_board_c_v2_bundle as bundle
        try:
            physical_replay = bundle.validate_completed_session_bundle(
                plan_bytes=plan_bytes,
                capture_manifest_bytes=capture_manifest_bytes,
                session=session_doc_for_bundle,
                **dict(physical_evidence_bundle),
            )
        except bundle.E4BoardCV2BundleError as exc:
            raise E4BoardCV2FinalizerError(str(exc)) from exc
        session, pre_time, runtime_time, post_time, runtime_hash = _validate_session(
            session_bytes, plan, plan_hash,
        )
        if capture_doc.get("runtime_preflight_sha256") != runtime_hash:
            raise E4BoardCV2FinalizerError("capture preflight snapshot differs from the completed session")
        if capture_doc.get("roles") != {
            "receiver_board": "Board C", "source_board": "Board B", "idle_board": "Board A",
        }:
            raise E4BoardCV2FinalizerError("capture manifest role aliases do not match A-idle / B-source / C-receiver")
        created = _utc(capture_doc.get("created_utc"), "capture manifest created_utc")
        capture_started_claim = _utc(capture_doc.get("capture_started_utc"), "capture_started_utc")
        capture_completed_claim = _utc(capture_doc.get("capture_completed_utc"), "capture_completed_utc")
        if not (pre_time < runtime_time <= created <= capture_started_claim <= capture_completed_claim <= post_time):
            raise E4BoardCV2FinalizerError("capture timestamps are not bracketed by the session state receipts")

        expected_evidence: set[str] = set()
        used_paths: set[str] = set()
        used_hashes: set[str] = set()
        planned_rows = plan["schedule"]
        first_started: datetime | None = None
        previous_completed: datetime | None = None
        last_completed: datetime | None = None
        final_records: list[dict[str, Any]] = []
        for index, (record_value, planned) in enumerate(zip(rows, planned_rows), start=1):
            record = _object(record_value, f"record {index}")
            _same_row_fields(record, planned, f"record {index}")
            refs: dict[str, dict[str, str]] = {}
            payloads: dict[str, bytes] = {}
            for field in (
                    "raw", "sidecar", "metadata", "cf32", "cf32_metadata",
                    "source_state", "binding"):
                refs[field], payloads[field] = _verify_reference(
                    record.get(field), f"record {index}.{field}", evidence_files,
                    used_paths, used_hashes,
                )
                expected_evidence.add(refs[field]["path"])
            raw_bytes = payloads["raw"]
            if len(raw_bytes) != 4096:
                raise E4BoardCV2FinalizerError(f"record {index} raw E4 capture must be exactly 4096 bytes")
            cf32_bytes = payloads["cf32"]
            if len(cf32_bytes) != 4096 * 2 * 4:
                raise E4BoardCV2FinalizerError(
                    f"record {index} CF32 capture must be exactly 4096 complex float32 samples"
                )
            try:
                sidecar = _parse_json(payloads["sidecar"], f"record {index} sidecar")
                metadata = _parse_json(payloads["metadata"], f"record {index} E4 metadata")
                cf32_metadata = _parse_json(payloads["cf32_metadata"], f"record {index} CF32 metadata")
                source = _parse_json(payloads["source_state"], f"record {index} source state")
                binding = _parse_json(payloads["binding"], f"record {index} capture binding")
            except E4BoardCV2FinalizerError:
                raise
            control, source_created = _validate_source_state(
                source, planned, plan, plan_hash, f"record {index} source state",
            )
            _validate_sidecar_and_metadata(
                sidecar, metadata, cf32_metadata, cf32_bytes, planned,
                refs["raw"], refs["sidecar"], refs["metadata"],
                refs["cf32"], refs["cf32_metadata"], control, f"record {index} sidecar",
            )
            if sidecar.get("e4_holdout") != {
                field: planned[field] for field in (
                    "sequence", "capture_id", "block", "pair_index_in_block", "pair_id",
                    "profile", "role", "active_first", "expected_frame_hex",
                )
            }:
                raise E4BoardCV2FinalizerError(f"record {index} sidecar does not bind its schedule row")
            idle_pre = _status_board_info(
                record.get("idle_board_pre_info"), "Board A", plan, f"record {index} idle pre-info",
            )
            idle_post = _status_board_info(
                record.get("idle_board_post_info"), "Board A", plan, f"record {index} idle post-info",
            )
            start, complete = _validate_binding(
                binding, planned, plan_hash, schedule_hash, refs, f"record {index} binding",
            )
            if not (start <= idle_pre <= idle_post <= source_created <= complete):
                raise E4BoardCV2FinalizerError(
                    f"record {index} idle-A checks and source-state receipt are not ordered inside the capture interval"
                )
            if (previous_completed is not None and start <= previous_completed):
                raise E4BoardCV2FinalizerError(f"record {index} starts before the previous row completed")
            if first_started is None:
                first_started = start
            previous_completed = complete
            last_completed = complete
            final_records.append(record)

        if expected_evidence != set(evidence_files):
            extras = sorted(set(evidence_files) - expected_evidence)
            missing = sorted(expected_evidence - set(evidence_files))
            raise E4BoardCV2FinalizerError(
                f"evidence mapping does not exactly match manifest references (extra={extras[:2]}, missing={missing[:2]})"
            )
        if first_started is None or last_completed is None:
            incomplete = True
            raise E4BoardCV2FinalizerError("capture manifest contains no complete row bindings")
        if (capture_started_claim != first_started
                or capture_completed_claim < last_completed
                or created > first_started
                or pre_time > first_started
                or runtime_time > first_started
                or post_time < last_completed):
            raise E4BoardCV2FinalizerError("manifest/session timestamps do not enclose the exact ordered capture interval")

        return {
            "schema": FINAL_SCHEMA,
            "claim_class": "PHYSICAL_FILE_EVIDENCE_VALIDATED",
            "result": "PASS",
            "replay_ready": True,
            "physical_execution_permitted": False,
            "physical_operations_by_finalizer": "NONE",
            "radio_emission_by_finalizer": False,
            "seed_origin_proof_available": False,
            "scope": (
                "Seed-bound prepare and restore terminals and their journals were replayed; both replay identities "
                "are bound to the capture manifest and pre/runtime/postrun state receipts. All 36 plan-bound E4 "
                "and CF32 capture files, Board A idle checks, Board B source states, Board C receiver metadata, "
                "and original-image/all-radio-off restoration receipts passed offline integrity validation. "
                "This checks supplied evidence structure and hashes; it cannot prove physical actions or CSPRNG "
                "origin, and it is not an RF calibration or independent RF measurement."
            ),
            "plan_sha256": plan_hash,
            "schedule_sha256": schedule_hash,
            "capture_manifest_sha256": _sha256(capture_manifest_bytes),
            "session_sha256": _sha256(session_bytes),
            "physical_transaction_replay": physical_replay,
            "capture_interval_utc": {
                "started": capture_doc["capture_started_utc"],
                "completed": capture_doc["capture_completed_utc"],
            },
            "session": session,
            "records": final_records,
        }
    except Exception as exc:
        if capture_doc is not None and isinstance(capture_doc, dict):
            records = capture_doc.get("records")
            if not isinstance(records, list) or len(records) != 36:
                incomplete = True
        return _failure_result(
            exc,
            plan_bytes=plan_bytes,
            capture_bytes=capture_manifest_bytes,
            session_bytes=session_bytes,
            capture_doc=capture_doc,
            incomplete=incomplete,
        )
