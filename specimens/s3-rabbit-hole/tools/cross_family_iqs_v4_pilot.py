#!/usr/bin/env python3
"""Fail-closed V4 COM16 IQS / COM24 bounded-source experiment runner.

The default command is inert: no serial ports open and no RF operation.  A
physical source-on run requires an explicit authorization flag, a frozen V4
preregistration hash, and a passing, hash-matched offline mock rehearsal.
Importing this module never imports pyserial or opens hardware.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import importlib.util
import itertools
import json
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable


RECEIVER_PORT = "COM16"
SOURCE_PORT = "COM24"
RECEIVER_BAUD = 2_000_000
SOURCE_BAUD = 115_200
IQS_DURATION_MS = 4500
IQS_COMMAND = "RX IQS 4500 128 8 6"
IQS_CONFIG_LINE = "IQS 16000000 128 8 7 0 2412"
IQSEND_ELAPSED_TOLERANCE_US = 10_000
EXPECTED_SAMPLE_COUNT = 562_500
SAMPLE_COUNT_TOLERANCE_PERCENT = 1
SCHEDULE_CUTOFF_MS = 4300
IQS_END_GUARD_MS = 200
MAX_SOURCE_STARTS = 5
TX_PULSE_MS = 30
RANDOMIZATION_ALGORITHM = "HMAC-SHA256-rejection-v1"
RANDOMIZATION_DOMAIN = b"SDR8266-V4-PAIR-ORDER-v1\x00"
MOCK_SCHEMA = "sdr8266-cross-family-iqs-v4-mock-rehearsal/1"
RUN_SCHEMA = "sdr8266-cross-family-iqs-v4-run/1"
LOCK_SCHEMA = "sdr8266-cross-family-iqs-v4-execution-lock/1"
ANALYSIS_TOOL_RELATIVE = Path("tools/analyze_cross_family_iqs_v4.py")
PRE_REGR_RELATIVE = Path(
    "evidence/physical/auxiliary/cross-family-iqs-com16-com24-20261130/preregistration-v4-draft.json"
)

EXPECTED_RECEIVER_REVISION = "3ab3b65bb62f2d9427ee33c2c3b627427e729294-dirty"


class V4PilotError(RuntimeError):
    """V4 execution plan, protocol, integrity, or safety gate failed."""


def _load_v3_protocol(repository_root: Path) -> Any:
    path = repository_root / "specimens" / "s3-rabbit-hole" / "tools" / "cross_family_iqs_tx_pilot.py"
    spec = importlib.util.spec_from_file_location("cross_family_iqs_v3_protocol", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load shared V3 serial protocol helpers at {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_v4_analyzer(repository_root: Path) -> Any:
    path = repository_root / ANALYSIS_TOOL_RELATIVE
    spec = importlib.util.spec_from_file_location("cross_family_iqs_v4_analyzer_for_runner", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load V4 sample-index analyzer at {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ROOT = Path(__file__).resolve().parents[3]
V3 = _load_v3_protocol(ROOT)
V4_ANALYZER = _load_v4_analyzer(ROOT)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def resolve_repo_path(relative_path: str, *, label: str) -> Path:
    path = Path(relative_path)
    if path.is_absolute() or ".." in path.parts:
        raise V4PilotError(f"{label} path must stay repository-relative")
    resolved = (ROOT / path).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise V4PilotError(f"{label} path resolves outside the repository") from exc
    return resolved


def canonical_orders() -> tuple[tuple[tuple[str, str], ...], ...]:
    """Lexicographic combinations of exactly two ON-then-OFF positions."""
    return tuple(
        tuple(("ON", "OFF") if index in selected else ("OFF", "ON") for index in range(5))
        for selected in itertools.combinations(range(5), 2)
    )


def canonical_assignments() -> list[list[list[str]]]:
    return [[list(pair) for pair in assignment] for assignment in canonical_orders()]


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def assignments_sha256(assignments: list[list[list[str]]] | None = None) -> str:
    return sha256_bytes(_canonical_json(assignments if assignments is not None else canonical_assignments()))


def derive_assignment_index(seed_hex: str, preregistration_sha256: str) -> tuple[int, int]:
    """Map a 32-byte CSPRNG seed to [0,10) with HMAC rejection sampling.

    The HMAC message binds the draw to this exact frozen preregistration.  The
    rejection limit removes modulo bias and makes the schedule reproducible by
    the offline analyzer from the recorded seed.
    """
    try:
        seed = bytes.fromhex(seed_hex)
        prereg_hash = bytes.fromhex(preregistration_sha256)
    except ValueError as exc:
        raise V4PilotError("randomization seed or preregistration SHA-256 is not hexadecimal") from exc
    if len(seed) != 32:
        raise V4PilotError("randomization seed must contain exactly 32 bytes")
    if len(prereg_hash) != 32:
        raise V4PilotError("preregistration SHA-256 must contain exactly 32 bytes")
    range_size = 1 << 256
    accept_below = range_size - range_size % 10
    for counter in itertools.count():
        message = RANDOMIZATION_DOMAIN + prereg_hash + counter.to_bytes(8, "big")
        value = int.from_bytes(hmac.new(seed, message, hashlib.sha256).digest(), "big")
        if value < accept_below:
            return value % 10, counter
    raise AssertionError("unreachable")


def selected_assignment_index(seed_hex: str, preregistration_sha256: str) -> int:
    return derive_assignment_index(seed_hex, preregistration_sha256)[0]


def make_randomization_receipt(
    *,
    preregistration_sha256: str,
    mock_rehearsal_receipt_sha256: str,
    seed: bytes | None = None,
    now_ns: Callable[[], int] = time.perf_counter_ns,
) -> dict[str, Any]:
    """Create the single CSPRNG draw and a reproducible balanced assignment."""
    seed_bytes = secrets.token_bytes(32) if seed is None else seed
    seed_hex = seed_bytes.hex()
    assignments = canonical_assignments()
    selected_index, counter = derive_assignment_index(seed_hex, preregistration_sha256)
    draw_perf_ns = now_ns()
    selected_order = assignments[selected_index]
    return {
        "algorithm": RANDOMIZATION_ALGORITHM,
        "seed_hex": seed_hex,
        "seed_sha256": sha256_bytes(seed_bytes),
        "counter": counter,
        "assignments": assignments,
        "assignments_sha256": assignments_sha256(assignments),
        "selected_index": selected_index,
        "selected_order": selected_order,
        "selected_order_sha256": sha256_bytes(_canonical_json(selected_order)),
        "preregistration_sha256": preregistration_sha256.upper(),
        "mock_rehearsal_receipt_sha256": mock_rehearsal_receipt_sha256.upper(),
        "draw_complete_perf_counter_ns": draw_perf_ns,
        "draw_complete_utc": utc_now(),
        "source_port_open_perf_counter_ns": None,
        "source_port_open_utc": None,
    }


def mark_source_open(randomization: dict[str, Any], *, source_port_open_perf_counter_ns: int) -> None:
    draw_ns = randomization.get("draw_complete_perf_counter_ns")
    if not isinstance(draw_ns, int) or source_port_open_perf_counter_ns <= draw_ns:
        raise V4PilotError("COM24 open must occur after the recorded randomization draw")
    randomization["source_port_open_perf_counter_ns"] = source_port_open_perf_counter_ns
    randomization["source_port_open_utc"] = utc_now()


def load_preregistration(path: Path) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
        document = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise V4PilotError(f"cannot read V4 preregistration: {exc}") from exc
    if not isinstance(document, dict) or document.get("schema") != "sdr8266-cross-family-iqs-v4-preregistration/1":
        raise V4PilotError("preregistration schema is not V4")
    return document, sha256_bytes(raw)


def validate_fixed_plan(preregistration: dict[str, Any]) -> dict[str, Any]:
    """Validate the fixed V4 hardware, source, timing, statistic, and safety design."""
    devices = preregistration.get("devices_and_fixed_configuration", {})
    receiver = devices.get("receiver", {})
    source = devices.get("source", {})
    schedule = preregistration.get("experimental_schedule", {})
    randomization = schedule.get("randomization", {})
    condition_windows = schedule.get("condition_windows", {})
    budget = schedule.get("run_budget", {})
    timing = preregistration.get("timing_model", {})
    origin = timing.get("origin_parameter", {})
    analysis = preregistration.get("analysis_plan", {})
    thresholds = analysis.get("thresholds", {})
    source_off_ref = preregistration.get("source_off_admission_receipt", {})
    installation_ref = preregistration.get("installation_source_receipt", {})
    sections = {
        "devices_and_fixed_configuration": devices,
        "receiver": receiver,
        "source": source,
        "experimental_schedule": schedule,
        "randomization": randomization,
        "condition_windows": condition_windows,
        "run_budget": budget,
        "timing_model": timing,
        "origin_parameter": origin,
        "analysis_plan": analysis,
        "thresholds": thresholds,
        "source_off_admission_receipt": source_off_ref,
        "installation_source_receipt": installation_ref,
    }
    for label, value in sections.items():
        if not isinstance(value, dict):
            raise V4PilotError(f"V4 preregistration section {label} must be an object")

    expected_receiver = {
        "port": RECEIVER_PORT,
        "device": "ESP32-S3",
        "mode": "bounded receive-only IQS",
        "command": IQS_COMMAND,
        "configuration_line": IQS_CONFIG_LINE,
        "nominal_pair_rate_hz": 125_000,
        "nominal_frame_count": 512,
        "nominal_frame_interval_ms": 4.096,
    }
    mismatches = {key: (receiver.get(key), expected) for key, expected in expected_receiver.items() if receiver.get(key) != expected}
    if mismatches:
        raise V4PilotError(f"fixed COM16 safe-RX identity/configuration mismatch: {mismatches!r}")
    if receiver.get("sample_format") != "Interleaved signed 8-bit I,Q complex pairs":
        raise V4PilotError("COM16 sample representation differs from fixed V4 IQS configuration")

    expected_source = {
        "port": SOURCE_PORT,
        "device": "ESP8266EX",
        "firmware": "sdr8266-tx-fixed-2412 0.1.18",
        "profile": "LOW_POWER_ISM_2412",
        "one_shot_mode": "RAWBURST_WINDOW",
        "pulse_ms": TX_PULSE_MS,
        "sdk_timer_deadline_ms": 100,
    }
    mismatches = {key: (source.get(key), expected) for key, expected in expected_source.items() if source.get(key) != expected}
    if mismatches:
        raise V4PilotError(f"fixed COM24 TX profile/artifact mismatch: {mismatches!r}")
    receiver_sha = receiver.get("sha256")
    source_sha = source.get("artifact_sha256")
    if not isinstance(receiver_sha, str) or len(receiver_sha) != 64 or any(char not in "0123456789abcdefABCDEF" for char in receiver_sha):
        raise V4PilotError("V4 plan must bind a 64-digit safe-RX image SHA-256")
    if not isinstance(source_sha, str) or len(source_sha) != 64 or any(char not in "0123456789abcdefABCDEF" for char in source_sha):
        raise V4PilotError("V4 plan must bind a 64-digit TX artifact SHA-256")
    if receiver.get("revision") != EXPECTED_RECEIVER_REVISION:
        raise V4PilotError("COM16 safe-RX revision differs from the only admitted receiver image")
    reported = source.get("reported_fixed_values", {})
    expected_reported = {
        "channel": 1,
        "center_mhz_nominal": 2412,
        "tone_k": 0,
        "ask": 63,
        "apwr_code": 32,
        "measured_rf_power": False,
    }
    if reported != expected_reported:
        raise V4PilotError("COM24 LOW_POWER_ISM_2412 fixed reported values differ from V4")

    def validate_pinned_receipt(ref: dict[str, Any], label: str) -> dict[str, str]:
        path_value = ref.get("path")
        digest = ref.get("sha256")
        if not isinstance(path_value, str) or not path_value or Path(path_value).is_absolute() or ".." in Path(path_value).parts:
            raise V4PilotError(f"V4 plan must pin a repository-relative {label} path")
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdefABCDEF" for char in digest):
            raise V4PilotError(f"V4 plan must pin a 64-digit {label} SHA-256")
        return {"path": Path(path_value).as_posix(), "sha256": digest.upper()}

    source_off_input = (
        validate_pinned_receipt(source_off_ref, "source-off admission receipt")
        if source_off_ref else None
    )
    installation_input = (
        validate_pinned_receipt(installation_ref, "installation/source receipt")
        if installation_ref else None
    )

    if condition_windows.get("duration_ms") != TX_PULSE_MS:
        raise V4PilotError("V4 must numerically register exact 30 ms OFF and ON windows")
    off_description = condition_windows.get("off", "")
    on_description = condition_windows.get("on", "")
    if not isinstance(off_description, str) or not isinstance(on_description, str) or "30 ms" not in off_description or "30 ms" not in on_description:
        raise V4PilotError("OFF and ON controller windows must explicitly state 30 ms")
    if budget.get("iqs_duration_ms") != IQS_DURATION_MS or budget.get("maximum_source_on_events") != MAX_SOURCE_STARTS:
        raise V4PilotError("V4 IQS duration or five-start bound differs from the fixed runner")
    if budget.get("maximum_active_pulse_time_ms") != 150 or budget.get("maximum_session_count") != 1 or budget.get("retries") != 0:
        raise V4PilotError("V4 pulse budget, session count, or no-retry rule differs from the fixed runner")
    if budget.get("iqs_end_guard_ms") != IQS_END_GUARD_MS or budget.get("abort_cutoff_ms") != SCHEDULE_CUTOFF_MS:
        raise V4PilotError("V4 cutoff/end-guard values differ from the fixed runner")

    if origin.get("grid_start_ms") != 4.096 or origin.get("grid_end_ms") != 24.576 or origin.get("grid_step_ms") != 1.024 or origin.get("grid_points") != 21:
        raise V4PilotError("V4 sample-index origin search differs from the fixed 21-point grid")
    if analysis.get("iqsend_elapsed_target_us") != IQS_DURATION_MS * 1000 or analysis.get("iqsend_elapsed_tolerance_ms") != 10 or analysis.get("expected_sample_count") != EXPECTED_SAMPLE_COUNT or analysis.get("sample_count_tolerance_percent") != 1:
        raise V4PilotError("V4 IQSEND elapsed/sample-extent tolerances must be 10 ms and 1 percent")
    if analysis.get("tie_rule") != "all_maximizing_origins_must_pass_effect_thresholds":
        raise V4PilotError("V4 must require effect thresholds at every maximizing origin")

    if analysis.get("metric_id") != "UNCTR_MEAN_I2_PLUS_Q2_PER_IQS_FRAME_V1":
        raise V4PilotError("V4 primary metric ID differs from the fixed uncentered-IQ power definition")
    metric = analysis.get("primary_frame_metric", "").lower()
    effect = analysis.get("pair_effect", "").lower()
    statistic = analysis.get("origin_selection", "").lower()
    randomization_description = analysis.get("exact_randomization_null", {})
    if not all(term in metric for term in ("uncentered", "i^2+q^2", "signed 8-bit")):
        raise V4PilotError("V4 primary metric must be the registered uncentered signed-IQ power metric")
    if not all(term in effect for term in ("median", "delta_db", "arithmetic mean", "five")):
        raise V4PilotError("V4 pair effect/statistic must use five paired median-power deltas")
    if "complete fixed 21-point" not in statistic or "maximum" not in statistic:
        raise V4PilotError("V4 must maximize one common statistic over the complete 21-point grid")
    if "all 10 balanced assignments" not in randomization_description.get("space", ""):
        raise V4PilotError("V4 randomization space must explicitly enumerate all ten balanced assignments")
    if thresholds.get("valid_pairs") != 5 or thresholds.get("positive_pair_deltas") != 4 or thresholds.get("minimum_median_pair_delta_db") != 3.0 or thresholds.get("maximum_exact_lag_adjusted_p") != 0.10:
        raise V4PilotError("V4 candidate thresholds differ from the fixed analysis")
    return {
        "receiver_artifact_sha256": receiver_sha.upper(),
        "source_artifact_sha256": source_sha.upper(),
        "receiver_artifact": receiver.get("artifact"),
        "receiver_revision": receiver["revision"],
        "source_firmware": source["firmware"],
        "source_off_receipt": source_off_input,
        "installation_source_receipt": installation_input,
    }


def validate_frozen_plan(preregistration: dict[str, Any], expected_sha256: str, actual_sha256: str) -> dict[str, Any]:
    status = str(preregistration.get("status", "")).upper()
    if "FROZEN" not in status or any(marker in status for marker in ("DRAFT", "HOLD", "NOT EXECUTED")):
        raise V4PilotError("physical mode requires a frozen non-DRAFT, non-HOLD V4 preregistration")
    if not expected_sha256 or expected_sha256.upper() != actual_sha256.upper():
        raise V4PilotError("supplied frozen preregistration SHA-256 does not match the exact plan bytes")
    fixed = validate_fixed_plan(preregistration)
    randomization = preregistration.get("experimental_schedule", {}).get("randomization", {})
    if randomization.get("seed_to_index_algorithm") != RANDOMIZATION_ALGORITHM:
        raise V4PilotError("frozen preregistration does not bind the V4 seed-to-index algorithm")
    if randomization.get("assignments") != canonical_assignments():
        raise V4PilotError("frozen preregistration assignments differ from the canonical ten-order list")
    if fixed.get("source_off_receipt") is None or fixed.get("installation_source_receipt") is None:
        raise V4PilotError("frozen V4 plan must pin source-off and installation/source receipt paths and hashes")
    return fixed


def validate_mock_rehearsal(
    path: Path,
    *,
    expected_sha256: str,
    preregistration_sha256: str,
    runner_sha256: str | None = None,
    analyzer_sha256: str | None = None,
    test_source_sha256: str | None = None,
) -> dict[str, Any]:
    if not expected_sha256 or sha256_file(path) != expected_sha256.upper():
        raise V4PilotError("mock-rehearsal receipt SHA-256 does not match the supplied hash")
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise V4PilotError(f"cannot load mock-rehearsal receipt: {exc}") from exc
    if not isinstance(receipt, dict):
        raise V4PilotError("mock-rehearsal receipt root must be a JSON object")
    if receipt.get("schema") != MOCK_SCHEMA or receipt.get("result") != "PASS":
        raise V4PilotError("mock-rehearsal receipt is not a passing V4 rehearsal")
    if receipt.get("preregistration_sha256") != preregistration_sha256.upper():
        raise V4PilotError("mock rehearsal is bound to a different V4 preregistration")
    if receipt.get("randomization_algorithm") != RANDOMIZATION_ALGORITHM:
        raise V4PilotError("mock rehearsal used a different randomization algorithm")
    if (
        receipt.get("hardware_access") is not False
        or receipt.get("com_ports_opened") != []
        or receipt.get("physical_port_open_calls") != 0
        or receipt.get("physical_device_io") is not False
        or receipt.get("serial_module_imported") is not False
        or receipt.get("rf_transmissions") != 0
    ):
        raise V4PilotError("mock-rehearsal receipt does not prove offline-only operation")
    checks = receipt.get("checks", {})
    if not isinstance(checks, dict):
        raise V4PilotError("mock-rehearsal checks section is malformed")
    required_checks = {
        "all_ten_schedules_complete": True,
        "start_ack_timeout_aborts_without_retry": True,
        "disconnect_aborts_without_retry": True,
        "tx_stop_and_readback_failure_aborts": True,
        "iqs_loss_aborts_and_estops": True,
        "source_reset_aborts_safe_off": True,
        "initial_off_verification_failure_estops_and_rechecks": True,
        "prestart_off_verification_failure_estops_without_start": True,
        "final_off_verification_failure_estops_and_rechecks": True,
        "reader_readiness_failure_estops_before_source_start": True,
        "reader_join_receipt_failure_estops_and_rechecks": True,
    }
    if any(checks.get(key) is not value for key, value in required_checks.items()):
        raise V4PilotError("mock rehearsal does not contain all required pass/fault-path checks")
    if receipt.get("assignments") != canonical_assignments() or receipt.get("assignments_sha256") != assignments_sha256():
        raise V4PilotError("mock rehearsal does not bind the canonical ten balanced assignments")
    schedule_runs = receipt.get("schedule_runs", [])
    if not isinstance(schedule_runs, list) or len(schedule_runs) != 10 or any(
        row.get("order") != expected
        or row.get("pair_count") != 5
        or row.get("source_start_writes") != 5
        or row.get("potential_starts") != 5
        or row.get("estop_writes") != 0
        or row.get("cutoff_pass") is not True
        or row.get("source_off") is not True
        for row, expected in zip(schedule_runs, canonical_assignments())
    ):
        raise V4PilotError("mock rehearsal full-schedule records disagree with the canonical assignments")
    hashes = receipt.get("implementation_sha256", {})
    if not isinstance(hashes, dict):
        raise V4PilotError("mock-rehearsal implementation hashes are malformed")
    if runner_sha256 and hashes.get("runner") != runner_sha256.upper():
        raise V4PilotError("mock rehearsal does not bind the current V4 runner hash")
    if analyzer_sha256 and hashes.get("analyzer") != analyzer_sha256.upper():
        raise V4PilotError("mock rehearsal does not bind the current V4 analyzer hash")
    if test_source_sha256 and hashes.get("focused_tests") != test_source_sha256.upper():
        raise V4PilotError("mock rehearsal does not bind the current V4 focused-test source hash")
    if runner_sha256 and hashes.get("mock_source") != runner_sha256.upper():
        raise V4PilotError("mock rehearsal does not bind its in-memory mock source implementation")
    return receipt


def validate_installation_receipt(
    path: Path,
    *,
    expected_sha256: str,
    fixed_plan: dict[str, Any],
) -> dict[str, Any]:
    if not expected_sha256 or sha256_file(path) != expected_sha256.upper():
        raise V4PilotError("firmware installation/source receipt SHA-256 does not match the supplied hash")
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise V4PilotError(f"cannot load firmware installation/source receipt: {exc}") from exc
    if not isinstance(receipt, dict):
        raise V4PilotError("firmware installation/source receipt root must be a JSON object")
    if receipt.get("schema") != "sdr8266-v4-installation-source-receipt/1" or receipt.get("result") != "PASS":
        raise V4PilotError("firmware installation/source receipt schema or result is not PASS")
    receiver_sha = receipt.get("receiver_artifact_sha256")
    source_sha = receipt.get("source_artifact_sha256")
    if not isinstance(receiver_sha, str) or receiver_sha.upper() != fixed_plan["receiver_artifact_sha256"]:
        raise V4PilotError("installation receipt receiver_artifact_sha256 differs from the frozen V4 image")
    if not isinstance(source_sha, str) or source_sha.upper() != fixed_plan["source_artifact_sha256"]:
        raise V4PilotError("source receipt source_artifact_sha256 differs from the frozen V4 image")
    if not isinstance(receipt.get("limits"), str) or not receipt["limits"].strip():
        raise V4PilotError("installation/source receipt must state the limits of its historical evidence")

    def verify_records(container: dict[str, Any], label: str, required_roles: set[str]) -> dict[str, bytes]:
        rows = container.get("records", [])
        if not isinstance(rows, list):
            raise V4PilotError(f"{label} evidence records must be a list")
        records: dict[str, bytes] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise V4PilotError(f"{label} evidence record is malformed")
            role = row.get("role")
            relative = row.get("path")
            digest = row.get("sha256")
            if not isinstance(role, str) or not isinstance(relative, str) or not isinstance(digest, str):
                raise V4PilotError(f"{label} evidence record lacks role/path/SHA-256")
            record_path = Path(relative)
            if record_path.is_absolute() or ".." in record_path.parts:
                raise V4PilotError(f"{label} evidence path must stay repository-relative")
            resolved = resolve_repo_path(relative, label=f"{label} evidence")
            if not resolved.is_file() or sha256_file(resolved) != digest.upper():
                raise V4PilotError(f"{label} evidence file is missing or hash-mismatched: {relative}")
            if role in records:
                raise V4PilotError(f"{label} evidence role is duplicated: {role}")
            records[role] = resolved.read_bytes()
        missing_roles = required_roles - records.keys()
        if missing_roles:
            raise V4PilotError(f"{label} provenance lacks records: {sorted(missing_roles)}")
        return records

    receiver_provenance = receipt.get("receiver_provenance", {})
    source_provenance = receipt.get("source_provenance", {})
    if not isinstance(receiver_provenance, dict) or not isinstance(source_provenance, dict):
        raise V4PilotError("installation/source provenance sections must be objects")
    if receiver_provenance.get("image_write_verified") is not True or receiver_provenance.get("image_write_bytes") != 661_968:
        raise V4PilotError("safe-RX installation record must prove the pinned 661,968-byte image write")
    receiver_records = verify_records(receiver_provenance, "receiver", {"safe_rx_install_log"})
    receiver_log = receiver_records["safe_rx_install_log"].decode("utf-8", errors="replace")
    if "Wrote 661968 bytes" not in receiver_log or "Hash of data verified." not in receiver_log:
        raise V4PilotError("safe-RX installation log lacks the pinned write size or verification result")

    if source_provenance.get("flash_bytes") != 289_728 or source_provenance.get("flash_verification") != "Hash of data verified.":
        raise V4PilotError("TX installation receipt must prove the fixed 289,728-byte hash-verified write")
    source_records = verify_records(
        source_provenance,
        "source",
        {"tx_build_receipt", "tx_flash_log", "tx_postflash_status", "tx_safeoff_status", "tx_pre_source_status"},
    )
    try:
        build_receipt = json.loads(source_records["tx_build_receipt"].decode("utf-8"))
        postflash = json.loads(source_records["tx_postflash_status"].decode("utf-8"))
        safeoff = json.loads(source_records["tx_safeoff_status"].decode("utf-8"))
        presource = json.loads(source_records["tx_pre_source_status"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise V4PilotError("TX build/status provenance JSON is malformed") from exc
    if not isinstance(build_receipt, dict):
        raise V4PilotError("TX build receipt root must be a JSON object")
    flash_log = source_records["tx_flash_log"].decode("utf-8", errors="replace")
    build_sha = build_receipt.get("sha256")
    if build_receipt.get("result") != "PASS" or build_receipt.get("bytes") != 289_728 or not isinstance(build_sha, str) or build_sha.upper() != fixed_plan["source_artifact_sha256"]:
        raise V4PilotError("TX build receipt does not bind the exact pinned 289,728-byte source artifact")
    if "Wrote 289728 bytes" not in flash_log or "Hash of data verified." not in flash_log:
        raise V4PilotError("TX flash log lacks the pinned write size or verification result")

    def source_status_ok(document: Any, *, require_gate: bool) -> bool:
        stack = [document]
        dicts: list[dict[str, Any]] = []
        strings: list[str] = []
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                dicts.append(item)
                stack.extend(item.values())
            elif isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, str):
                strings.append(item)
        identity_ok = any(
            row.get("chip") == "ESP8266EX"
            and row.get("version") == "0.1.18"
            and row.get("firmware") == "sdr8266-tx-fixed-2412"
            for row in dicts
        )
        radio_off_ok = any(
            row.get("radio") == "off"
            and row.get("shutdown_checks_passed") is True
            and row.get("tone_gate_off_readback") is True
            and row.get("pbus_teardown_ok") is True
            and row.get("manual_mode_off_readback") is True
            and row.get("wifi_off_readback") is True
            for row in dicts
        )
        gate_off_ok = any(
            row == {"active": 0, "gate": 0, "index": 0, "remaining_us": 0}
            for row in dicts
        ) or "TG 0 0 0 0" in strings
        return identity_ok and radio_off_ok and (gate_off_ok or not require_gate)

    if not source_status_ok(postflash, require_gate=False) or not source_status_ok(safeoff, require_gate=False):
        raise V4PilotError("TX post-flash/safe-off status does not prove exact firmware and shutdown readbacks")
    if not source_status_ok(presource, require_gate=True):
        raise V4PilotError("TX pre-source status does not prove exact firmware, radio-off, and TG-off")
    return receipt


def validate_source_off_gate_receipt(
    path: Path,
    *,
    expected_sha256: str,
) -> dict[str, Any]:
    """Verify the preregistered no-source 4.5 s capture, including raw CRCs."""
    if not path.is_file() or sha256_file(path) != expected_sha256.upper():
        raise V4PilotError("pinned source-off admission receipt is missing or has the wrong SHA-256")
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise V4PilotError(f"cannot load source-off admission receipt: {exc}") from exc
    if not isinstance(receipt, dict):
        raise V4PilotError("source-off admission receipt root must be a JSON object")
    if receipt.get("result") != "PASS" or receipt.get("mode") != "receiver-only":
        raise V4PilotError("pinned source-off receipt must be a PASS receiver-only run")
    ports = receipt.get("ports", {})
    if not isinstance(ports, dict) or ports.get("receiver") != RECEIVER_PORT or ports.get("source") is not None:
        raise V4PilotError("source-off admission must use COM16 only and leave the source port unopened")
    if receipt.get("source_port_opened") is not False or receipt.get("source_start_writes", 0) != 0 or receipt.get("potential_source_starts", 0) != 0:
        raise V4PilotError("source-off admission receipt records possible source access or starts")
    identity = receipt.get("receiver_identity", {})
    if not isinstance(identity, dict):
        raise V4PilotError("source-off receiver identity section is malformed")
    if identity.get("revision") != EXPECTED_RECEIVER_REVISION or identity.get("profile") != "esp32s3" or "RX_IQS" not in identity.get("capabilities", []):
        raise V4PilotError("source-off receipt receiver identity does not match the pinned safe-RX build")
    if not str(identity.get("initial_safeinfo", "")).endswith(V3.SAFEINFO) or identity.get("safeinfo_after_tune") != V3.SAFEINFO:
        raise V4PilotError("source-off receipt does not prove radio-off state before/after tune")
    iqs = receipt.get("iqs", {})
    if not isinstance(iqs, dict):
        raise V4PilotError("source-off IQS receipt section is malformed")
    _validate_iqs_receipt(iqs)
    raw_name = iqs.get("raw_stream")
    if raw_name != "com16-iqs.iqs":
        raise V4PilotError("source-off receipt raw stream filename is unexpected")
    raw_path = (path.parent / raw_name).resolve()
    if raw_path.parent != path.parent.resolve() or sha256_file(raw_path) != iqs.get("raw_stream_sha256"):
        raise V4PilotError("source-off raw IQS stream is missing or differs from its recorded SHA-256")
    parser = V4_ANALYZER._load_v3_analysis(ROOT)
    try:
        frames = parser.parse_iqs_frames(raw_path.read_bytes(), iqs.get("frames", []))
    except Exception as exc:
        raise V4PilotError(f"source-off raw IQS CRC/index validation failed: {exc}") from exc
    sample_extent = sum(frame.count for frame in frames)
    if not frames or frames[0].sample_index != 0:
        raise V4PilotError("source-off frame sequence does not begin at sample_index zero")
    if abs(sample_extent - EXPECTED_SAMPLE_COUNT) > EXPECTED_SAMPLE_COUNT * SAMPLE_COUNT_TOLERANCE_PERCENT / 100:
        raise V4PilotError("source-off sample-index extent fails the registered 4.5 s tolerance")
    if iqs.get("final_safeinfo") != V3.SAFEINFO or iqs.get("rxidle") != "RXIDLE":
        raise V4PilotError("source-off capture did not finish in receiver radio-off idle")
    return {
        "result": "PASS",
        "raw_iqs": raw_path.as_posix(),
        "raw_iqs_sha256": iqs["raw_stream_sha256"],
        "frame_count": len(frames),
        "sample_count": sample_extent,
        "elapsed_us": iqs["device_report"]["elapsed_us"],
        "final_safeinfo": iqs["final_safeinfo"],
    }


class SourceControllerV4(V3.SourceController):
    """V3 fixed-pulse protocol controller with a per-run V4 randomized order."""

    def __init__(self, *args: Any, pair_orders: Iterable[Iterable[str]], **kwargs: Any) -> None:
        self.pair_orders = tuple(tuple(order) for order in pair_orders)
        if self.pair_orders not in canonical_orders():
            raise V4PilotError("V4 source schedule is not one of the ten balanced assignments")
        super().__init__(*args, **kwargs)

    def _verify_off_now(self, stage: str, *, check_iqs: bool = True) -> dict[str, Any]:
        # The inherited flag describes the last known state. Invalidate it
        # before every fresh readback so a failed query cannot leave a stale
        # True value that suppresses the ESTOP path.
        self.source_verified_off = False
        result = super()._verify_off_now(stage, check_iqs=check_iqs)
        self.source_verified_off = True
        return result

    def projected_finish_ms(self, pair_index: int, condition_index: int, *, arm_needed: bool = True) -> float:
        elapsed_ms = (self.now_ns() - self.session_start_ns) / 1_000_000
        remaining = 0.0
        for p_index in range(pair_index, len(self.pair_orders)):
            start_condition = condition_index if p_index == pair_index else 0
            order = self.pair_orders[p_index]
            for c_index in range(start_condition, len(order)):
                condition = order[c_index]
                current_arm_needed = arm_needed if (p_index == pair_index and c_index == condition_index) else True
                remaining += self._project_event_ms(condition, arm_needed=current_arm_needed)
            remaining += V3.PAIR_TRANSITION_MS
        return elapsed_ms + remaining

    def run_pairs(self) -> list[dict[str, Any]]:
        if not self.source_verified_off:
            raise V3.PilotError("COM24 initial identity/off gate has not passed")
        pair_records: list[dict[str, Any]] = []
        try:
            for pair_index, order in enumerate(self.pair_orders):
                self._check_iqs()
                record: dict[str, Any] = {"pair": pair_index + 1, "order": list(order), "events": []}
                for condition_index, condition in enumerate(order):
                    self._check_iqs()
                    if condition == "OFF":
                        event = self._run_off_window(pair_index)
                        record["events"].append(event)
                        self.events.append(event)
                    else:
                        event = self._run_on_event(pair_index, condition_index)
                        record["events"].append(event)
                    if self.source_start_writes > MAX_SOURCE_STARTS:
                        raise V3.PilotError("V4 source-start write count exceeded five")
                pair_records.append(record)
                self.sleep(V3.PAIR_TRANSITION_MS / 1000)
                self._check_iqs()
            elapsed_ms = (self.now_ns() - self.session_start_ns) / 1_000_000
            if elapsed_ms > self.schedule_cutoff_ms:
                raise V3.PilotError(f"actual V4 schedule completion {elapsed_ms:.3f} ms exceeded cutoff")
            if elapsed_ms + IQS_END_GUARD_MS > self.session_duration_ms:
                raise V3.PilotError("V4 schedule did not retain the 200 ms IQS end guard")
            if self.source_start_writes != MAX_SOURCE_STARTS or self.potential_starts != MAX_SOURCE_STARTS:
                raise V3.PilotError("successful V4 schedule must account for exactly five potential starts")
            return pair_records
        except Exception as exc:
            if self.in_flight_on_event is not None:
                self.events.append({
                    "incomplete_on_event": self.in_flight_on_event,
                    "error": f"{type(exc).__name__}: {exc}",
                })
                self.in_flight_on_event = None
            if not self.emergency_attempted:
                recovery = self.emergency_stop(f"v4_abort:{type(exc).__name__}:{exc}")
                self.events.append({"emergency_stop": recovery})
            raise


class _MockClock:
    def __init__(self) -> None:
        self.ns = 1_000_000_000

    def now_ns(self) -> int:
        return self.ns

    def sleep(self, seconds: float) -> None:
        self.ns += max(1, int(seconds * 1_000_000_000))


class _MockHealth:
    def __init__(self) -> None:
        self.error: str | None = None

    def check_healthy(self) -> None:
        if self.error:
            raise V3.PilotError(f"mock IQS health failure: {self.error}")


def _valid_mock_iqs_receipt() -> dict[str, Any]:
    return {
        "result": "PASS",
        "command": IQS_COMMAND,
        "duration_ms": IQS_DURATION_MS,
        "config": {
            "input_rate_hz": 16_000_000, "decimation": 128, "bits": 8,
            "shift": 7, "mode": 0, "center_mhz": 2412,
        },
        "device_report": {
            "elapsed_us": IQS_DURATION_MS * 1000, "frames": 1, "status": 0,
            "drops": 0, "abandoned": 0, "stopped_by_host": 0,
        },
        "sample_count": EXPECTED_SAMPLE_COUNT,
        "frame_count": 1,
        "frames": [{"sample_index": 0}],
        "errors": [],
        "rxidle": "RXIDLE",
        "final_safeinfo": V3.SAFEINFO,
    }


class _MockIqsReader:
    def __init__(self, *, failure: str | None = None) -> None:
        self.failure = failure
        self.stream_error: str | None = None
        self.join_calls = 0
        self.receipt_calls = 0

    def join(self, _timeout: float) -> None:
        self.join_calls += 1

    def is_alive(self) -> bool:
        return self.failure == "join_timeout"

    def receipt(self) -> dict[str, Any]:
        self.receipt_calls += 1
        if self.failure == "receipt_exception":
            raise OSError("injected receipt serialization failure")
        receipt = _valid_mock_iqs_receipt()
        if self.failure == "invalid_receipt":
            receipt["result"] = "FAIL"
        return receipt


def _verify_source_off_or_estop(
    source: Any,
    *,
    stage: str,
    recovery_controller: V3.SourceController | None,
    force_estop: bool = False,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Verify COM24 off; on any failed verification, ESTOP and verify again.

    This helper is deliberately usable before a V4 controller exists. A port
    open is already a physical control boundary, so controller construction,
    schedule validation, or initial status failures must still leave an
    unconditional best-effort ESTOP/readback path available.
    """
    check_controller = recovery_controller or V3.SourceController(
        source, _MockHealth(), session_start_ns=time.perf_counter_ns()
    )
    check_error: Exception | None = None
    status: dict[str, Any] | None = None
    if force_estop:
        check_error = V4PilotError(f"{stage} abort policy requires one ESTOP before final readback")
    else:
        try:
            status = check_controller.verify_initial_off()
        except Exception as exc:
            check_error = exc
        else:
            if recovery_controller is not None:
                recovery_controller.source_verified_off = True
            return status, None

    recovery = recovery_controller or check_controller
    recovery.source_verified_off = False
    if recovery.emergency_attempted:
        raise V4PilotError(
            f"{stage} COM24 recovery cannot issue a second ESTOP: {check_error}"
        ) from check_error
    try:
        estop_receipt = recovery.emergency_stop(
            f"v4_{stage}_{'abort' if force_estop else 'off_verification_failure'}"
        )
    except Exception as estop_error:
        raise V4PilotError(
            f"{stage} COM24 off verification failed; ESTOP/readback failed: {estop_error}"
        ) from estop_error

    # ESTOP's internal gate/INFO check is followed by a fresh complete
    # identity+gate readback. Keep the run failed even if recovery works.
    final_controller = V3.SourceController(
        source, _MockHealth(), session_start_ns=time.perf_counter_ns()
    )
    try:
        final_status = final_controller.verify_initial_off()
    except Exception as final_error:
        raise V4PilotError(
            f"{stage} COM24 off verification failed; ESTOP was attempted but final readback failed: {final_error}"
        ) from final_error
    if recovery_controller is not None:
        recovery_controller.source_verified_off = True
    return final_status, {
        "stage": stage,
        "initial_verification_error": None if force_estop else f"{type(check_error).__name__}: {check_error}",
        "abort_estop_required": force_estop,
        "estop": estop_receipt,
        "final_readback": final_status,
        "run_must_abort": True,
    }


def _mock_info_line() -> str:
    return json.dumps({
        "type": "info", "firmware": V3.TX_FIRMWARE, "version": V3.TX_VERSION,
        "chip": V3.TX_CHIP, "cpu_mhz": V3.TX_CPU_MHZ, "flash_bytes": V3.TX_FLASH_BYTES,
        "capabilities": "fixed-toneburst,rawburst-window,fixed-ook-frame", "radio": "off",
        "ask": V3.TX_ASK, "apwr_code": V3.TX_APWR_CODE, "shutdown_checks_passed": True,
        "tone_gate_off_readback": True, "pbus_teardown_ok": True,
        "manual_mode_off_readback": True, "wifi_off_readback": True,
        "tx_clock_disable_issued": True, "tx_clock_readback": False,
    }, separators=(",", ":"))


def _mock_stopped_line(reason: str, *, active: int, gate: int) -> str:
    return (
        f"TX_STOPPED reason={reason} radio=off shutdown_checks_passed=1 gate_off_readback=1 "
        "pbus_teardown_ok=1 manual_mode_off_readback=1 wifi_off_readback=1 "
        f"tx_clock_disable_issued=1 tx_clock_readback=false previous_active={active} "
        f"previous_gate_active={gate} tx_mode={'rawburst-window' if active else 'none'}\n"
    )


class _MockSourcePort:
    """In-memory protocol endpoint used only by mock rehearsal; never touches COM."""

    ARM_ACK = "TX_ARMED channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 arm_ms=5000 radio=armed\n"
    START_ACK = (
        "TX_STARTING mode=rawburst-window pulse_ms=30 sdk_timer_gate_deadline_ms=100 "
        "channel=1 center_mhz=2412 tone_k=0 ask=63 apwr_code=32 "
        "analog_scale_return_code=32 measured_rf_power=false\n"
    )

    def __init__(self, clock: _MockClock, health: _MockHealth, failure: str | None = None) -> None:
        self.clock = clock
        self.health = health
        self.failure = failure
        self.buffer = bytearray()
        self.commands: list[str] = []
        self.active = False
        self.armed = False
        self.pulse_end_ns: int | None = None
        self.estop_writes = 0
        self.start_writes = 0
        self.gate_query_count = 0
        self.inject_next_gate_mismatch = False
        self.disconnected = False
        self.bad_off_readback_pending = False

    def _line(self, text: str) -> None:
        self.buffer.extend(text.encode("ascii"))

    def _auto_stop(self) -> None:
        if self.active and self.pulse_end_ns is not None and self.clock.now_ns() >= self.pulse_end_ns:
            self.active = False
            self.armed = False
            self.pulse_end_ns = None
            self._line(_mock_stopped_line("rawburst-window-complete", active=1, gate=1))

    def write(self, data: bytes) -> int:
        if self.disconnected:
            raise OSError("mock COM24 disconnected")
        command = data.decode("ascii").strip()
        self.commands.append(command)
        if command == "INFO":
            self._line(_mock_info_line() + "\n")
        elif command == "TX GATE?":
            self.gate_query_count += 1
            self.clock.sleep(3.796 / 1000)
            self._auto_stop()
            if self.inject_next_gate_mismatch:
                self.inject_next_gate_mismatch = False
                self._line("TG 0 1 0 0\n")
            elif self.failure == "initial_gate_mismatch" and self.gate_query_count == 1:
                self._line("TG 0 1 0 0\n")
            elif self.failure == "first_event_off_gate_failure" and self.gate_query_count == 2:
                self._line("TG 0 1 0 0\n")
            elif self.bad_off_readback_pending:
                self.bad_off_readback_pending = False
                self._line("TG 0 1 0 0\n")
            elif self.active:
                remaining = max(0, int(((self.pulse_end_ns or self.clock.now_ns()) - self.clock.now_ns()) / 1000))
                self._line(f"TG 1 1 0 {remaining}\n")
            else:
                self._line("TG 0 0 0 0\n")
        elif command == V3.TX_ARM_COMMAND:
            if self.failure == "disconnect":
                self.disconnected = True
                raise OSError("mock COM24 disconnected during TX ARM")
            self.armed = True
            if self.failure != "arm_timeout":
                self.clock.sleep((V3.ARM_PHY_INIT_MIN_MS + V3.wire_ms(V3.WIRE_BYTES["arm_command_ack"], V3.SOURCE_BAUD)) / 1000)
                self._line(self.ARM_ACK)
        elif command == V3.TX_START_COMMAND:
            self.start_writes += 1
            self.clock.sleep(V3.wire_ms(V3.WIRE_BYTES["start_command_ack"], V3.SOURCE_BAUD) / 1000)
            self.active = True
            self.armed = False
            self.pulse_end_ns = self.clock.now_ns() + TX_PULSE_MS * 1_000_000
            if self.failure != "start_timeout":
                self._line(self.START_ACK)
            if self.failure == "iqs_loss":
                self.health.error = "injected sample stream loss after source start"
            if self.failure == "source_reset":
                self.active = False
                self.armed = False
                self.pulse_end_ns = None
                self._line("TX_STOPPED reason=reset radio=off shutdown_checks_passed=1 gate_off_readback=1\n")
        elif command == "TX STOP":
            if self.failure != "stop_timeout":
                self.clock.sleep(V3.wire_ms(V3.WIRE_BYTES["operator_stop_command_ack"], V3.SOURCE_BAUD) / 1000)
                self.active = False
                self.armed = False
                self.pulse_end_ns = None
                self._line(_mock_stopped_line("operator-stop", active=0, gate=0))
                if self.failure == "readback_mismatch":
                    self.bad_off_readback_pending = True
        elif command == "TX ESTOP":
            self.estop_writes += 1
            previous_active = int(self.active)
            self.active = False
            self.armed = False
            self.pulse_end_ns = None
            self._line(_mock_stopped_line("emergency-stop", active=previous_active, gate=previous_active))
        return len(data)

    def read(self, size: int = 1) -> bytes:
        if self.disconnected:
            raise OSError("mock COM24 disconnected")
        self._auto_stop()
        if not self.buffer:
            return b""
        count = min(size, len(self.buffer))
        data = bytes(self.buffer[:count])
        del self.buffer[:count]
        return data

    def close(self) -> None:
        return None


def _make_mock_controller(pair_orders: Iterable[Iterable[str]], *, failure: str | None = None) -> tuple[SourceControllerV4, _MockSourcePort, _MockHealth, _MockClock]:
    clock = _MockClock()
    health = _MockHealth()
    source = _MockSourcePort(clock, health, failure=failure)
    controller = SourceControllerV4(
        source,
        health,
        pair_orders=pair_orders,
        session_start_ns=clock.now_ns(),
        session_duration_ms=IQS_DURATION_MS,
        schedule_cutoff_ms=SCHEDULE_CUTOFF_MS,
        now_ns=clock.now_ns,
        sleep=clock.sleep,
    )
    controller.verify_initial_off()
    controller.session_start_ns = clock.now_ns()
    return controller, source, health, clock


def _run_mock_schedule(order: Iterable[Iterable[str]]) -> dict[str, Any]:
    controller, source, _health, clock = _make_mock_controller(order)
    started_at = clock.now_ns()
    pairs = controller.run_pairs()
    elapsed_ms = (clock.now_ns() - started_at) / 1_000_000
    return {
        "order": [list(pair) for pair in order],
        "orders_match": [pair["order"] for pair in pairs] == [list(pair) for pair in order],
        "pair_count": len(pairs),
        "off_window_ms": [
            event["window_ms"]
            for pair in pairs for event in pair["events"]
            if event.get("condition") == "OFF"
        ],
        "on_pulse_ms": [
            event["pulse_ms"]
            for pair in pairs for event in pair["events"]
            if event.get("condition") == "ON"
        ],
        "source_start_writes": controller.source_start_writes,
        "potential_starts": controller.potential_starts,
        "estop_writes": source.estop_writes,
        "elapsed_ms": elapsed_ms,
        "cutoff_pass": elapsed_ms <= SCHEDULE_CUTOFF_MS and elapsed_ms + IQS_END_GUARD_MS <= IQS_DURATION_MS,
        "source_off": controller.source_verified_off,
        "commands": source.commands,
    }


def _run_mock_failure(order: Iterable[Iterable[str]], failure: str) -> dict[str, Any]:
    controller, source, _health, _clock = _make_mock_controller(order, failure=failure)
    error: str | None = None
    try:
        controller.run_pairs()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "failure": failure,
        "aborted": error is not None,
        "error": error,
        "source_start_writes": controller.source_start_writes,
        "potential_starts": controller.potential_starts,
        "estop_writes": source.estop_writes,
        "estop_attempted": controller.emergency_attempted,
        "source_off": controller.source_verified_off,
        "commands": source.commands,
    }


def _run_mock_initial_off_failure(order: Iterable[Iterable[str]]) -> dict[str, Any]:
    clock = _MockClock()
    health = _MockHealth()
    source = _MockSourcePort(clock, health, failure="initial_gate_mismatch")
    controller = SourceControllerV4(
        source,
        health,
        pair_orders=order,
        session_start_ns=clock.now_ns(),
        session_duration_ms=IQS_DURATION_MS,
        schedule_cutoff_ms=SCHEDULE_CUTOFF_MS,
        now_ns=clock.now_ns,
        sleep=clock.sleep,
    )
    error: str | None = None
    recovery: dict[str, Any] | None = None
    try:
        _status, recovery = _verify_source_off_or_estop(
            source, stage="initial", recovery_controller=controller
        )
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "aborted": recovery is not None or error is not None,
        "error": error,
        "source_start_writes": controller.source_start_writes,
        "potential_starts": controller.potential_starts,
        "estop_writes": source.estop_writes,
        "estop_attempted": controller.emergency_attempted,
        "source_off": controller.source_verified_off,
        "commands": source.commands,
    }


def _run_mock_final_off_failure(order: Iterable[Iterable[str]]) -> dict[str, Any]:
    controller, source, _health, _clock = _make_mock_controller(order)
    error: str | None = None
    recovery: dict[str, Any] | None = None
    try:
        controller.run_pairs()
        source.inject_next_gate_mismatch = True
        _status, recovery = _verify_source_off_or_estop(
            source, stage="final", recovery_controller=controller
        )
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "aborted": recovery is not None or error is not None,
        "error": error,
        "source_start_writes": controller.source_start_writes,
        "potential_starts": controller.potential_starts,
        "estop_writes": source.estop_writes,
        "estop_attempted": controller.emergency_attempted,
        "source_off": controller.source_verified_off,
        "commands": source.commands,
    }


def _run_mock_reader_readiness_failure(order: Iterable[Iterable[str]]) -> dict[str, Any]:
    controller, source, _health, _clock = _make_mock_controller(order)
    error: str | None = None
    recovery: dict[str, Any] | None = None
    try:
        # Models IQS reader readiness failing after COM24 has verified off but
        # before run_pairs can issue its first schedule operation.
        _status, recovery = _verify_source_off_or_estop(
            source,
            stage="reader_readiness_failure",
            recovery_controller=controller,
            force_estop=True,
        )
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    return {
        "aborted": recovery is not None or error is not None,
        "error": error,
        "source_start_writes": controller.source_start_writes,
        "potential_starts": controller.potential_starts,
        "estop_writes": source.estop_writes,
        "estop_attempted": controller.emergency_attempted,
        "source_off": controller.source_verified_off,
        "commands": source.commands,
    }


def _run_mock_reader_finalize_failure(order: Iterable[Iterable[str]], failure: str) -> dict[str, Any]:
    controller, source, _health, _clock = _make_mock_controller(order)
    reader = _MockIqsReader(failure=failure)
    receipt, error, recovery = _finalize_iqs_capture(reader, source, controller)
    return {
        "failure": failure,
        "aborted": error is not None,
        "error": error,
        "receipt_result": receipt.get("result") if isinstance(receipt, dict) else None,
        "reader_join_calls": reader.join_calls,
        "reader_receipt_calls": reader.receipt_calls,
        "source_start_writes": controller.source_start_writes,
        "potential_starts": controller.potential_starts,
        "estop_writes": source.estop_writes,
        "estop_attempted": controller.emergency_attempted,
        "source_off": controller.source_verified_off,
        "recovery_verified_off": bool(recovery and recovery.get("estop", {}).get("verified_off")),
        "commands": source.commands,
    }


def build_mock_rehearsal(
    *,
    preregistration_sha256: str,
    runner_path: Path | None = None,
    analyzer_path: Path | None = None,
) -> dict[str, Any]:
    assignments = canonical_assignments()
    schedule_runs = [_run_mock_schedule(assignment) for assignment in assignments]
    failure_order = assignments[0]
    failures = {
        "start_timeout": _run_mock_failure(failure_order, "start_timeout"),
        "disconnect": _run_mock_failure(failure_order, "disconnect"),
        "stop_timeout": _run_mock_failure(failure_order, "stop_timeout"),
        "readback_mismatch": _run_mock_failure(failure_order, "readback_mismatch"),
        "iqs_loss": _run_mock_failure(failure_order, "iqs_loss"),
        "source_reset": _run_mock_failure(failure_order, "source_reset"),
        "first_event_off_gate_failure": _run_mock_failure(failure_order, "first_event_off_gate_failure"),
        "initial_off_gate_failure": _run_mock_initial_off_failure(failure_order),
        "final_off_gate_failure": _run_mock_final_off_failure(failure_order),
        "reader_readiness_failure_before_start": _run_mock_reader_readiness_failure(failure_order),
        "reader_join_timeout": _run_mock_reader_finalize_failure(failure_order, "join_timeout"),
        "invalid_iqs_receipt": _run_mock_reader_finalize_failure(failure_order, "invalid_receipt"),
        "iqs_receipt_exception": _run_mock_reader_finalize_failure(failure_order, "receipt_exception"),
    }
    schedule_pass = all(
        row["orders_match"] and row["pair_count"] == 5 and row["source_start_writes"] == 5
        and row["potential_starts"] == 5 and row["estop_writes"] == 0 and row["cutoff_pass"] and row["source_off"]
        and row["off_window_ms"] == [30.0] * 5 and row["on_pulse_ms"] == [30] * 5
        for row in schedule_runs
    )
    start_timeout_pass = (
        failures["start_timeout"]["aborted"]
        and failures["start_timeout"]["source_start_writes"] == 1
        and failures["start_timeout"]["potential_starts"] == 1
        and failures["start_timeout"]["commands"].count("TX START RAWBURST_WINDOW") == 1
        and failures["start_timeout"]["estop_writes"] == 1
        and failures["start_timeout"]["source_off"]
    )
    disconnect_pass = (
        failures["disconnect"]["aborted"] and failures["disconnect"]["source_start_writes"] == 0
        and failures["disconnect"]["commands"].count("TX START RAWBURST_WINDOW") == 0
        and failures["disconnect"]["estop_attempted"] is True
        and failures["disconnect"]["estop_writes"] == 0
    )
    stop_timeout_pass = (
        failures["stop_timeout"]["aborted"]
        and failures["stop_timeout"]["source_start_writes"] == 1
        and failures["stop_timeout"]["commands"].count("TX START RAWBURST_WINDOW") == 1
        and failures["stop_timeout"]["commands"].count("TX STOP") == 1
        and failures["stop_timeout"]["estop_writes"] == 1
        and failures["stop_timeout"]["source_off"]
    )
    readback_mismatch_pass = (
        failures["readback_mismatch"]["aborted"]
        and failures["readback_mismatch"]["source_start_writes"] == 1
        and failures["readback_mismatch"]["commands"].count("TX START RAWBURST_WINDOW") == 1
        and failures["readback_mismatch"]["commands"].count("TX STOP") == 1
        and failures["readback_mismatch"]["estop_writes"] == 1
        and failures["readback_mismatch"]["source_off"]
    )
    iqs_loss_pass = (
        failures["iqs_loss"]["aborted"]
        and failures["iqs_loss"]["source_start_writes"] == 1
        and failures["iqs_loss"]["commands"].count("TX START RAWBURST_WINDOW") == 1
        and failures["iqs_loss"]["estop_writes"] == 1
        and failures["iqs_loss"]["source_off"]
    )
    source_reset_pass = (
        failures["source_reset"]["aborted"]
        and failures["source_reset"]["source_start_writes"] == 1
        and failures["source_reset"]["commands"].count("TX START RAWBURST_WINDOW") == 1
        and failures["source_reset"]["estop_writes"] == 1
        and failures["source_reset"]["source_off"]
    )
    initial_off_failure_pass = (
        failures["initial_off_gate_failure"]["aborted"]
        and failures["initial_off_gate_failure"]["source_start_writes"] == 0
        and failures["initial_off_gate_failure"]["potential_starts"] == 0
        and failures["initial_off_gate_failure"]["commands"].count("TX ESTOP") == 1
        and failures["initial_off_gate_failure"]["source_off"]
    )
    prestart_off_failure_pass = (
        failures["first_event_off_gate_failure"]["aborted"]
        and failures["first_event_off_gate_failure"]["source_start_writes"] == 0
        and failures["first_event_off_gate_failure"]["potential_starts"] == 0
        and failures["first_event_off_gate_failure"]["commands"].count("TX START RAWBURST_WINDOW") == 0
        and failures["first_event_off_gate_failure"]["commands"].count("TX ESTOP") == 1
        and failures["first_event_off_gate_failure"]["source_off"]
    )
    final_off_failure_pass = (
        failures["final_off_gate_failure"]["aborted"]
        and failures["final_off_gate_failure"]["source_start_writes"] == MAX_SOURCE_STARTS
        and failures["final_off_gate_failure"]["commands"].count("TX ESTOP") == 1
        and failures["final_off_gate_failure"]["source_off"]
    )
    reader_readiness_failure_pass = (
        failures["reader_readiness_failure_before_start"]["aborted"]
        and failures["reader_readiness_failure_before_start"]["source_start_writes"] == 0
        and failures["reader_readiness_failure_before_start"]["potential_starts"] == 0
        and failures["reader_readiness_failure_before_start"]["estop_writes"] == 1
        and failures["reader_readiness_failure_before_start"]["estop_attempted"] is True
        and failures["reader_readiness_failure_before_start"]["source_off"]
    )
    reader_finalize_failure_pass = all(
        failures[name]["aborted"]
        and failures[name]["reader_join_calls"] == 1
        and failures[name]["reader_receipt_calls"] == 1
        and failures[name]["source_start_writes"] == 0
        and failures[name]["potential_starts"] == 0
        and failures[name]["estop_attempted"] is True
        and failures[name]["estop_writes"] == 1
        and failures[name]["source_off"]
        and failures[name]["recovery_verified_off"]
        for name in ("reader_join_timeout", "invalid_iqs_receipt", "iqs_receipt_exception")
    )
    implementation: dict[str, str] = {}
    root = Path(__file__).resolve().parents[3]
    runner = runner_path or Path(__file__).resolve()
    analyzer = analyzer_path or root / ANALYSIS_TOOL_RELATIVE
    v3_path = root / "specimens" / "s3-rabbit-hole" / "tools" / "cross_family_iqs_tx_pilot.py"
    if runner.is_file():
        implementation["runner"] = sha256_file(runner)
        implementation["mock_source"] = sha256_file(runner)
    if analyzer.is_file():
        implementation["analyzer"] = sha256_file(analyzer)
    if v3_path.is_file():
        implementation["shared_v3_protocol"] = sha256_file(v3_path)
    tests_path = root / "tests" / "test_cross_family_iqs_v4_pilot.py"
    if tests_path.is_file():
        implementation["focused_tests"] = sha256_file(tests_path)
    checks = {
        "all_ten_schedules_complete": schedule_pass,
        "start_ack_timeout_aborts_without_retry": start_timeout_pass,
        "disconnect_aborts_without_retry": disconnect_pass,
        "tx_stop_and_readback_failure_aborts": stop_timeout_pass and readback_mismatch_pass,
        "iqs_loss_aborts_and_estops": iqs_loss_pass,
        "source_reset_aborts_safe_off": source_reset_pass,
        "initial_off_verification_failure_estops_and_rechecks": initial_off_failure_pass,
        "prestart_off_verification_failure_estops_without_start": prestart_off_failure_pass,
        "final_off_verification_failure_estops_and_rechecks": final_off_failure_pass,
        "reader_readiness_failure_estops_before_source_start": reader_readiness_failure_pass,
        "reader_join_receipt_failure_estops_and_rechecks": reader_finalize_failure_pass,
    }
    return {
        "schema": MOCK_SCHEMA,
        "created_utc": utc_now(),
        "result": "PASS" if all(checks.values()) else "FAIL",
        "preregistration_sha256": preregistration_sha256.upper(),
        "randomization_algorithm": RANDOMIZATION_ALGORITHM,
        "assignments": assignments,
        "assignments_sha256": assignments_sha256(assignments),
        "schedule_runs": [
            {key: value for key, value in row.items() if key != "commands"}
            for row in schedule_runs
        ],
        "failure_paths": failures,
        "checks": checks,
        "implementation_sha256": implementation,
        "hardware_access": False,
        "com_ports_opened": [],
        "physical_port_open_calls": 0,
        "physical_device_io": False,
        "serial_module_imported": False,
        "rf_transmissions": 0,
        "scope": "In-memory protocol mocks only; no COM, USB, GPIO, radio, or physical board operation.",
    }


def write_json_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(value, output, indent=2)
        output.write("\n")
        output.flush()


def _open_serial(port_name: str, baud: int) -> Any:
    """Open one hardcoded authorized port; pyserial is imported only on call."""
    import serial  # type: ignore[import-not-found]

    device = serial.Serial()
    device.port = port_name
    device.baudrate = baud
    device.timeout = V3.POLL_SLICE_MS / 1000
    device.write_timeout = 0.5
    device.dtr = False
    device.rts = False
    try:
        device.open()
        if port_name == RECEIVER_PORT:
            time.sleep(1.0)
            deadline = time.monotonic() + 3.0
            quiet_since = time.monotonic()
            drained = 0
            while time.monotonic() < deadline:
                waiting = device.in_waiting
                if waiting:
                    drained += len(device.read(waiting))
                    quiet_since = time.monotonic()
                elif time.monotonic() - quiet_since >= 0.25:
                    break
                else:
                    time.sleep(0.02)
            device.reset_input_buffer()
            device._sdr_startup_bytes_discarded = drained
    except Exception:
        # Opening can fail after the OS driver has allocated part of the
        # handle. close() is idempotent in pySerial, so attempt it even when
        # `is_open` itself is uncertain. No commands have been written at this
        # point, and TX firmware starts with its radio/gate disabled.
        try:
            device.close()
        except Exception:
            pass
        raise
    return device


def _verify_receiver(port: Any, fixed_plan: dict[str, Any]) -> dict[str, Any]:
    identity = V3._verify_receiver(port)
    if identity.get("initial_safeinfo") != V3.SAFEINFO or identity.get("safeinfo_after_tune") != V3.SAFEINFO:
        raise V4PilotError("COM16 safe-RX must remain exactly radio-off before and after tuning")
    identity["firmware"] = "ESP-SDR S3 safe-RX adaptation 0.1.0"
    identity["artifact_sha256"] = fixed_plan["receiver_artifact_sha256"]
    if identity.get("revision") != V3.SAFE_RX_REVISION or identity.get("profile") != V3.SAFE_RX_PROFILE or "RX_IQS" not in identity.get("capabilities", []):
        raise V4PilotError("COM16 safe-RX revision/profile/capabilities mismatch")
    return identity


def _start_iqs(port: Any, output_dir: Path) -> tuple[Any, int, str]:
    reader_cls = V3.IqsStreamReader
    config = V3.validate_iqs_config(IQS_CONFIG_LINE)
    command = IQS_COMMAND
    payload = (command + "\n").encode("ascii")
    if port.write(payload) != len(payload):
        raise V4PilotError("short COM16 V4 IQS command write")
    deadline = time.perf_counter_ns() + 5000 * 1_000_000
    first = V3._line_from_prefix(
        port, V3._read_exact(port, 1, deadline, now_ns=time.perf_counter_ns), deadline,
        now_ns=time.perf_counter_ns,
    )
    if first != "RXACTIVE bounded":
        raise V4PilotError(f"COM16 did not enter bounded V4 RX: {first!r}")
    config_line = V3._line_from_prefix(
        port, V3._read_exact(port, 1, deadline, now_ns=time.perf_counter_ns), deadline,
        now_ns=time.perf_counter_ns,
    )
    config_ns = time.perf_counter_ns()
    parsed = V3.validate_iqs_config(config_line)
    if parsed != config:
        raise V4PilotError("COM16 returned a V4 IQS configuration mismatch")
    reader = reader_cls(
        port,
        output_dir / "com16-iqs.iqs",
        config,
        config_ns,
        duration_ms=IQS_DURATION_MS,
        command=command,
    )
    reader.start()
    return reader, config_ns, config_line


def _validate_iqs_receipt(iqs: dict[str, Any]) -> None:
    if iqs.get("result") != "PASS" or iqs.get("command") != IQS_COMMAND or iqs.get("duration_ms") != IQS_DURATION_MS:
        raise V4PilotError("V4 IQS result/command/duration failed")
    config = iqs.get("config", {})
    if config != {
        "input_rate_hz": 16_000_000, "decimation": 128, "bits": 8,
        "shift": 7, "mode": 0, "center_mhz": 2412,
    }:
        raise V4PilotError("V4 IQS sample settings differ from the fixed receiver path")
    report = iqs.get("device_report") or {}
    elapsed_us = report.get("elapsed_us")
    if not isinstance(elapsed_us, int) or abs(elapsed_us - IQS_DURATION_MS * 1000) > IQSEND_ELAPSED_TOLERANCE_US:
        raise V4PilotError("IQSEND elapsed_us falls outside the preregistered ±10 ms tolerance")
    sample_count = iqs.get("sample_count")
    tolerance = EXPECTED_SAMPLE_COUNT * SAMPLE_COUNT_TOLERANCE_PERCENT / 100
    if not isinstance(sample_count, int) or abs(sample_count - EXPECTED_SAMPLE_COUNT) > tolerance:
        raise V4PilotError("IQS sample extent falls outside the preregistered ±1 percent tolerance")
    if report.get("frames") != iqs.get("frame_count") or report.get("status") != 0 or report.get("drops") != 0 or report.get("abandoned") != 0 or report.get("stopped_by_host") != 0:
        raise V4PilotError("IQSEND integrity, count, drop, abandon, or stop checks failed")
    if iqs.get("errors") or iqs.get("rxidle") != "RXIDLE" or iqs.get("final_safeinfo") != V3.SAFEINFO:
        raise V4PilotError("IQS stream errors or receiver safe-off teardown check failed")
    if not iqs.get("frames") or iqs["frames"][0].get("sample_index") != 0:
        raise V4PilotError("V4 IQS frame stream does not begin at sample_index zero")


def _finalize_iqs_capture(
    reader: Any,
    source: Any,
    controller: SourceControllerV4 | None,
) -> tuple[dict[str, Any] | None, str | None, dict[str, Any] | None]:
    """Join and validate bounded IQS; any failure trips one COM24 ESTOP.

    The safe-off gate applies to join timeouts, stream-reported errors,
    receipt exceptions, and malformed/failed receipts, even if the source has
    not yet started. This function never retries ESTOP when the controller
    already attempted it during an earlier abort.
    """
    errors: list[str] = []
    receipt: dict[str, Any] | None = None
    try:
        reader.join((IQS_DURATION_MS + V3.IQS_JOIN_SLACK_MS) / 1000)
        if reader.is_alive():
            errors.append("bounded IQS reader exceeded its join deadline")
    except Exception as exc:
        errors.append(f"IQS reader join failed: {type(exc).__name__}: {exc}")
    try:
        if reader.stream_error:
            errors.append(f"IQS stream failed: {reader.stream_error}")
    except Exception as exc:
        errors.append(f"IQS stream status failed: {type(exc).__name__}: {exc}")
    try:
        receipt = reader.receipt()
        _validate_iqs_receipt(receipt)
    except Exception as exc:
        errors.append(f"V4 IQS receipt validation failed: {type(exc).__name__}: {exc}")

    if not errors:
        return receipt, None, None
    recovery: dict[str, Any] | None = None
    recovery_error: str | None = None
    if source is not None and (controller is None or not controller.emergency_attempted):
        try:
            _status, recovery = _verify_source_off_or_estop(
                source,
                stage="capture_integrity_abort",
                recovery_controller=controller,
                force_estop=True,
            )
        except Exception as exc:
            recovery_error = f"capture-failure ESTOP/off readback failed: {type(exc).__name__}: {exc}"
    if recovery_error:
        errors.append(recovery_error)
    return receipt, "; ".join(errors), recovery


def _execution_lock(
    *,
    preregistration_sha256: str,
    mock_rehearsal_receipt_sha256: str,
    randomization: dict[str, Any],
    fixed_plan: dict[str, Any],
    runner_path: Path,
    analyzer_path: Path,
    installation_receipt_path: Path,
    installation_receipt_sha256: str,
    source_off_receipt_path: Path,
    source_off_receipt_sha256: str,
    source_off_raw_iqs_sha256: str,
) -> dict[str, Any]:
    v3_path = ROOT / "specimens" / "s3-rabbit-hole" / "tools" / "cross_family_iqs_tx_pilot.py"
    tests_path = ROOT / "tests" / "test_cross_family_iqs_v4_pilot.py"
    return {
        "schema": LOCK_SCHEMA,
        "created_utc": utc_now(),
        "preregistration_sha256": preregistration_sha256.upper(),
        "mock_rehearsal_receipt_sha256": mock_rehearsal_receipt_sha256.upper(),
        "runner_sha256": sha256_file(runner_path),
        "shared_v3_protocol_sha256": sha256_file(v3_path),
        "analyzer_sha256": sha256_file(analyzer_path),
        "mock_source_sha256": sha256_file(runner_path),
        "focused_test_source_sha256": sha256_file(tests_path),
        "installation_source_receipt": installation_receipt_path.resolve().as_posix(),
        "installation_source_receipt_sha256": installation_receipt_sha256.upper(),
        "source_off_admission_receipt": source_off_receipt_path.resolve().as_posix(),
        "source_off_admission_receipt_sha256": source_off_receipt_sha256.upper(),
        "source_off_raw_iqs_sha256": source_off_raw_iqs_sha256.upper(),
        "receiver_artifact_sha256": fixed_plan["receiver_artifact_sha256"],
        "source_artifact_sha256": fixed_plan["source_artifact_sha256"],
        "randomization": randomization,
        "randomization_binding": {
            "seed_sha256": randomization["seed_sha256"],
            "assignments_sha256": randomization["assignments_sha256"],
            "selected_order_sha256": randomization["selected_order_sha256"],
        },
        "source_port_open_timestamp_semantics": "monotonic timestamp captured at the pre-open boundary immediately before lock serialization; COM24 open follows lock write",
    }


def execute_v4_with_ports(
    receiver: Any,
    source: Any,
    receiver_identity_verified: dict[str, Any],
    output_dir: Path,
    *,
    preregistration: dict[str, Any],
    fixed_plan: dict[str, Any],
    preregistration_sha256: str,
    mock_rehearsal_receipt_sha256: str,
    randomization: dict[str, Any],
    analyzer_path: Path,
    installation_receipt_path: Path,
    installation_receipt_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Run V4 against supplied ports. Public for deterministic port-mock tests."""
    output_dir.mkdir(parents=True, exist_ok=True)
    receiver_identity: dict[str, Any] | None = None
    source_identity: dict[str, Any] | None = None
    reader: Any | None = None
    controller: SourceControllerV4 | None = None
    pair_records: list[dict[str, Any]] = []
    error: str | None = None
    iqs_receipt: dict[str, Any] | None = None
    capture_recovery: dict[str, Any] | None = None
    preflight: dict[str, Any] = {"result": "FAIL"}
    post_source: dict[str, Any] = {"result": "FAIL", "radio_off": False, "gate_off": False}
    final_hardware: dict[str, Any] = {
        "result": "FAIL", "COM16_radio_uninitialized_off": False,
        "COM24_radio_gate_off": False, "firmware_restoration": "separate manual gate; not performed by this runner",
    }
    try:
        receiver_identity = receiver_identity_verified
        seed_ready_ns = int(randomization["draw_complete_perf_counter_ns"])
        if time.perf_counter_ns() < seed_ready_ns:
            raise V4PilotError("randomization timestamp is in the future")
        # The caller opens COM24 only after recording this monotonic timestamp.
        source_open_ns = randomization.get("source_port_open_perf_counter_ns")
        if not isinstance(source_open_ns, int) or source_open_ns <= seed_ready_ns:
            raise V4PilotError("randomization draw must precede COM24 open")
        controller = SourceControllerV4(
            source,
            _MockHealth(),
            pair_orders=randomization["selected_order"],
            session_start_ns=time.perf_counter_ns(),
            session_duration_ms=IQS_DURATION_MS,
            schedule_cutoff_ms=SCHEDULE_CUTOFF_MS,
        )
        source_identity, initial_recovery = _verify_source_off_or_estop(
            source,
            stage="initial",
            recovery_controller=controller,
        )
        source_identity["profile"] = "LOW_POWER_ISM_2412"
        source_identity["artifact_sha256"] = fixed_plan["source_artifact_sha256"]
        if initial_recovery is not None:
            raise V4PilotError(
                "COM24 initial off verification failed; ESTOP and final readback completed, so the run is aborted"
            )
        preflight = {
            "result": "PASS",
            "COM16": {
                "initial_safeinfo": receiver_identity["initial_safeinfo"],
                "safeinfo_after_tune": receiver_identity["safeinfo_after_tune"],
                "firmware": receiver_identity["firmware"],
                "revision": receiver_identity["revision"],
                "artifact_sha256": receiver_identity["artifact_sha256"],
            },
            "COM24": dict(source_identity),
        }
        reader, config_ns, config_line = _start_iqs(receiver, output_dir)
        reader.wait_ready(timeout_ms=500)
        controller.iqs_health = reader
        controller.session_start_ns = config_ns
        pair_records = controller.run_pairs()
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        if source is not None and (controller is None or not controller.emergency_attempted):
            try:
                recovery_status, recovery = _verify_source_off_or_estop(
                    source,
                    stage="abort",
                    recovery_controller=controller,
                    force_estop=True,
                )
                if recovery is not None:
                    error += "; safe-off recovery required ESTOP after a failed readback"
                if controller is not None:
                    controller.source_verified_off = recovery_status.get("radio") == "off"
            except Exception as recovery_exc:
                error += f"; safe-off verification failed: {type(recovery_exc).__name__}: {recovery_exc}"
    finally:
        if reader is not None:
            iqs_receipt, capture_error, capture_recovery = _finalize_iqs_capture(
                reader, source, controller
            )
            if capture_error:
                error = (error + "; " if error else "") + capture_error

    final_source: dict[str, Any] | None = None
    source_recovery: dict[str, Any] | None = None
    if source is not None:
        try:
            final_source, source_recovery = _verify_source_off_or_estop(
                source,
                stage="final",
                recovery_controller=controller,
            )
            final_source["profile"] = "LOW_POWER_ISM_2412"
            final_source["artifact_sha256"] = fixed_plan["source_artifact_sha256"]
            if source_recovery is not None:
                error = (error + "; " if error else "") + "final COM24 off verification failed and required ESTOP recovery"
            post_source = {
                "result": "PASS",
                "radio_off": final_source.get("radio") == "off",
                "gate_off": final_source.get("gate") == {"active": 0, "gate": 0, "index": 0, "remaining_us": 0},
                "source_identity": final_source,
                "recovery": source_recovery,
            }
        except Exception as exc:
            error = (error + "; " if error else "") + f"final COM24 safe-off verification failed: {exc}"

    receiver_off = bool(iqs_receipt and iqs_receipt.get("final_safeinfo") == V3.SAFEINFO)
    source_off = post_source.get("radio_off") is True and post_source.get("gate_off") is True
    final_hardware.update({
        "COM16_radio_uninitialized_off": receiver_off,
        "COM24_radio_gate_off": source_off,
        "receiver_safeinfo": iqs_receipt.get("final_safeinfo") if iqs_receipt else None,
        "source_status": final_source,
        "capture_recovery": capture_recovery,
        "result": "PASS" if receiver_off and source_off else "FAIL",
    })
    if final_hardware["result"] != "PASS":
        error = (error + "; " if error else "") + "final receiver/source safe-off gate failed"

    result_pass = (
        error is None and len(pair_records) == 5 and controller is not None
        and controller.source_start_writes == 5 and controller.potential_starts == 5
        and iqs_receipt is not None and iqs_receipt.get("result") == "PASS"
        and post_source.get("result") == "PASS" and final_hardware.get("result") == "PASS"
    )
    run_receipt = {
        "schema": RUN_SCHEMA,
        "created_utc": utc_now(),
        "result": "PASS" if result_pass else "FAIL",
        "mode": "authorized-v4-source-association-pilot",
        "receiver_identity": receiver_identity,
        "source_identity_before_iqs": source_identity,
        "iqs_command": IQS_COMMAND,
        "iqs_duration_ms": IQS_DURATION_MS,
        "iqs_config_line": config_line if reader is not None else None,
        "iqs_config_ns": config_ns if reader is not None else None,
        "pairs": pair_records,
        "potential_source_starts": controller.potential_starts if controller else 0,
        "source_start_writes": controller.source_start_writes if controller else 0,
        "source_events": controller.events if controller else [],
        "projected_schedule_cutoff_ms": SCHEDULE_CUTOFF_MS,
        "iqs_end_guard_ms": IQS_END_GUARD_MS,
        "source_port_opened": True,
        "source_port_open_perf_counter_ns": randomization.get("source_port_open_perf_counter_ns"),
        "randomization": randomization,
        "frozen_preregistration_sha256": preregistration_sha256.upper(),
        "preregistration_sha256": preregistration_sha256.upper(),
        "mock_rehearsal_receipt_sha256": mock_rehearsal_receipt_sha256.upper(),
        "installation_source_receipt": installation_receipt_path.resolve().as_posix(),
        "installation_source_receipt_sha256": installation_receipt_sha256.upper(),
        "iqs": iqs_receipt,
        "capture_recovery": capture_recovery,
        "final_source_off": final_source,
        "error": error,
        "restoration": "Firmware flashing/restoration is a separate manual gate; no firmware was flashed or restored by this runner.",
    }
    # Sidecars use the fixed names consumed by the offline V4 analyzer.
    write_json_new(output_dir / "run-receipt.json", run_receipt)
    write_json_new(output_dir / "preflight.json", preflight)
    write_json_new(output_dir / "post-source-status.json", post_source)
    write_json_new(output_dir / "final-hardware-status.json", final_hardware)
    return run_receipt, preflight, post_source, final_hardware


def run_physical(
    *,
    preregistration_path: Path,
    frozen_preregistration_sha256: str,
    mock_rehearsal_receipt_path: Path,
    mock_rehearsal_sha256: str,
    output_dir: Path,
) -> dict[str, Any]:
    if preregistration_path.name != "preregistration-v4.json":
        raise V4PilotError("physical mode requires an explicit frozen copy named preregistration-v4.json; draft plans are rejected")
    preregistration, preregistration_sha = load_preregistration(preregistration_path)
    fixed_plan = validate_frozen_plan(
        preregistration,
        frozen_preregistration_sha256,
        preregistration_sha,
    )
    # Reuse the independent analyzer's fixed-artifact checks before opening
    # any COM port. In particular, a syntactically valid SHA in the plan is
    # insufficient if the local firmware image bytes do not match it.
    try:
        V4_ANALYZER.validate_v4_plan(preregistration)
    except Exception as exc:
        raise V4PilotError(f"V4 preregistration/artifact validation failed before COM access: {exc}") from exc
    mock_receipt = validate_mock_rehearsal(
        mock_rehearsal_receipt_path,
        expected_sha256=mock_rehearsal_sha256,
        preregistration_sha256=preregistration_sha,
        runner_sha256=sha256_file(Path(__file__).resolve()),
        analyzer_sha256=sha256_file(ROOT / ANALYSIS_TOOL_RELATIVE),
        test_source_sha256=sha256_file(ROOT / "tests" / "test_cross_family_iqs_v4_pilot.py"),
    )
    source_off_path = resolve_repo_path(fixed_plan["source_off_receipt"]["path"], label="source-off admission receipt")
    source_off_sha256 = fixed_plan["source_off_receipt"]["sha256"]
    source_off_gate = validate_source_off_gate_receipt(
        source_off_path,
        expected_sha256=source_off_sha256,
    )
    installation_source_receipt_path = resolve_repo_path(fixed_plan["installation_source_receipt"]["path"], label="installation/source receipt")
    installation_source_receipt_sha256 = fixed_plan["installation_source_receipt"]["sha256"]
    installation_receipt = validate_installation_receipt(
        installation_source_receipt_path,
        expected_sha256=installation_source_receipt_sha256,
        fixed_plan=fixed_plan,
    )
    if installation_receipt.get("result") != "PASS":
        raise V4PilotError("firmware installation/source receipt must be PASS before COM24 open")
    if output_dir.exists():
        raise V4PilotError(f"refusing to overwrite existing V4 run output: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=False)
    receiver = source = None
    source_open_attempted = False
    randomization: dict[str, Any] | None = None
    lock_sha256: str | None = None
    receipt: dict[str, Any]
    try:
        receiver = _open_serial(RECEIVER_PORT, RECEIVER_BAUD)
        receiver_identity = _verify_receiver(receiver, fixed_plan)
        # A single CSPRNG seed is created only after the frozen lock and mock
        # receipt pass, and before the transmitter port open call.
        randomization = make_randomization_receipt(
            preregistration_sha256=preregistration_sha,
            mock_rehearsal_receipt_sha256=mock_rehearsal_sha256,
        )
        # Capture the monotonic open boundary before writing the lock.  The
        # transmitter port is not opened until the lock is fully written.
        mark_source_open(randomization, source_port_open_perf_counter_ns=time.perf_counter_ns())
        lock = _execution_lock(
            preregistration_sha256=preregistration_sha,
            mock_rehearsal_receipt_sha256=mock_rehearsal_sha256,
            randomization=randomization,
            fixed_plan=fixed_plan,
            runner_path=Path(__file__).resolve(),
            analyzer_path=ROOT / ANALYSIS_TOOL_RELATIVE,
            installation_receipt_path=installation_source_receipt_path,
            installation_receipt_sha256=installation_source_receipt_sha256,
            source_off_receipt_path=source_off_path,
            source_off_receipt_sha256=source_off_sha256,
            source_off_raw_iqs_sha256=source_off_gate["raw_iqs_sha256"],
        )
        lock_path = output_dir / "execution-lock.json"
        write_json_new(lock_path, lock)
        lock_sha256 = sha256_file(lock_path)
        source_open_call_ns = time.perf_counter_ns()
        source_open_call_utc = utc_now()
        source_open_attempted = True
        source = _open_serial(SOURCE_PORT, SOURCE_BAUD)
        # Execute on the already-open ports and add the immutable lock identity
        # to the complete receipt and metadata sidecars.
        run_receipt, preflight, post_source, final_hardware = execute_v4_with_ports(
            receiver,
            source,
            receiver_identity,
            output_dir,
            preregistration=preregistration,
            fixed_plan=fixed_plan,
            preregistration_sha256=preregistration_sha,
            mock_rehearsal_receipt_sha256=mock_rehearsal_sha256,
            randomization=randomization,
            analyzer_path=ROOT / ANALYSIS_TOOL_RELATIVE,
            installation_receipt_path=installation_source_receipt_path,
            installation_receipt_sha256=installation_source_receipt_sha256,
        )
        run_receipt["execution_lock"] = lock_path.name
        run_receipt["execution_lock_sha256"] = lock_sha256
        run_receipt["source_port_open_call_perf_counter_ns"] = source_open_call_ns
        run_receipt["source_port_open_call_utc"] = source_open_call_utc
        run_receipt["installation_source_receipt_sha256"] = installation_source_receipt_sha256.upper()
        run_receipt["installation_source_receipt"] = installation_source_receipt_path.resolve().as_posix()
        run_receipt["source_off_admission_receipt"] = source_off_path.resolve().as_posix()
        run_receipt["source_off_admission_receipt_sha256"] = source_off_sha256
        run_receipt["source_off_gate"] = source_off_gate
        run_receipt["preflight"] = "preflight.json"
        run_receipt["post_source_status"] = "post-source-status.json"
        run_receipt["final_hardware_status"] = "final-hardware-status.json"
        run_receipt["inputs"] = {
            "preregistration": preregistration_path.resolve().as_posix(),
            "preregistration_sha256": preregistration_sha,
            "mock_rehearsal_receipt": mock_rehearsal_receipt_path.resolve().as_posix(),
            "mock_rehearsal_receipt_sha256": mock_rehearsal_sha256.upper(),
            "installation_source_receipt": installation_source_receipt_path.resolve().as_posix(),
            "installation_source_receipt_sha256": installation_source_receipt_sha256.upper(),
            "source_off_admission_receipt": source_off_path.resolve().as_posix(),
            "source_off_admission_receipt_sha256": source_off_sha256,
            "execution_lock": "execution-lock.json",
            "execution_lock_sha256": lock_sha256,
            "analyzer_sha256": lock["analyzer_sha256"],
            "controller_sha256": lock["runner_sha256"],
            "focused_test_source_sha256": lock["focused_test_source_sha256"],
        }
        # All analyzer inputs share one run directory; the lock is alongside
        # the run receipt and raw IQS data.
        run_root = output_dir
        run_receipt["execution_lock"] = "execution-lock.json"
        run_receipt["preflight"] = "preflight.json"
        run_receipt["post_source_status"] = "post-source-status.json"
        run_receipt["final_hardware_status"] = "final-hardware-status.json"
        (run_root / "run-receipt.json").write_text(json.dumps(run_receipt, indent=2) + "\n", encoding="utf-8")
        receipt = run_receipt
    except Exception as exc:
        gate_failure = {
            "schema": RUN_SCHEMA,
            "created_utc": utc_now(),
            "result": "BLOCKED_OR_FAIL",
            "error": f"{type(exc).__name__}: {exc}",
            "frozen_preregistration_sha256": preregistration_sha.upper(),
            "mock_rehearsal_receipt_sha256": mock_rehearsal_sha256.upper(),
            "installation_source_receipt_sha256": installation_source_receipt_sha256.upper(),
            "source_off_admission_receipt_sha256": source_off_sha256,
            "randomization": randomization,
            "execution_lock_sha256": lock_sha256,
            "receiver_port_opened": receiver is not None,
            "source_port_open_attempted": source_open_attempted,
            "source_start_writes": 0,
            "potential_source_starts": 0,
            "source_safe_off": "unverified",
            "rf_transmission_claim": "none by this runner; source state may be unverified if COM24 open/readback failed",
        }
        try:
            write_json_new(output_dir / "execution-gate-failure.json", gate_failure)
        except FileExistsError:
            pass
        raise
    finally:
        if source is not None:
            source.close()
        if receiver is not None:
            receiver.close()
    return receipt


def _default_output_dir() -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return ROOT / "evidence" / "physical" / "auxiliary" / "cross-family-iqs-com16-com24-20261130" / "runs" / f"v4-{stamp}"


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path)
    parser.add_argument("--output-dir", type=Path, default=_default_output_dir())
    parser.add_argument("--mock-rehearsal", action="store_true", help="run complete protocol mocks only; no COM or RF")
    parser.add_argument("--mock-output", type=Path)
    parser.add_argument("--execute-authorized-v4", action="store_true", help="explicitly authorize the exact frozen V4 physical experiment")
    parser.add_argument("--frozen-preregistration-sha256")
    parser.add_argument("--mock-rehearsal-receipt", type=Path)
    parser.add_argument("--mock-rehearsal-sha256")
    args = parser.parse_args(argv)
    if args.mock_rehearsal and args.execute_authorized_v4:
        parser.error("mock rehearsal and physical V4 execution are mutually exclusive")
    if not args.mock_rehearsal and not args.execute_authorized_v4:
        print(json.dumps({
            "mode": "inert-default",
            "hardware_access": False,
            "com_ports_opened": [],
            "rf_transmissions": 0,
            "message": "No hardware was opened. Use --mock-rehearsal for offline rehearsal or the separately gated --execute-authorized-v4 path.",
        }, indent=2))
        return 0
    try:
        preregistration_path = args.preregistration or (ROOT / PRE_REGR_RELATIVE)
        prereg, prereg_sha = load_preregistration(preregistration_path)
        validate_fixed_plan(prereg)
        if args.mock_rehearsal:
            output = args.mock_output or args.output_dir / "mock-rehearsal.json"
            if output.exists():
                raise V4PilotError(f"refusing to overwrite existing mock receipt: {output}")
            receipt = build_mock_rehearsal(preregistration_sha256=prereg_sha)
            write_json_new(output, receipt)
            print(json.dumps({"result": receipt["result"], "mock_receipt": output.as_posix(), "sha256": sha256_file(output), "checks": receipt["checks"]}, indent=2))
            return 0 if receipt["result"] == "PASS" else 1
        missing = [
            name for name, value in (
                ("--preregistration (frozen preregistration-v4.json)", args.preregistration),
                ("--frozen-preregistration-sha256", args.frozen_preregistration_sha256),
                ("--mock-rehearsal-receipt", args.mock_rehearsal_receipt),
                ("--mock-rehearsal-sha256", args.mock_rehearsal_sha256),
            ) if not value
        ]
        if missing:
            raise V4PilotError("physical mode requires " + ", ".join(missing))
        receipt = run_physical(
            preregistration_path=args.preregistration,
            frozen_preregistration_sha256=args.frozen_preregistration_sha256,
            mock_rehearsal_receipt_path=args.mock_rehearsal_receipt,
            mock_rehearsal_sha256=args.mock_rehearsal_sha256,
            output_dir=args.output_dir,
        )
        print(json.dumps({"result": receipt["result"], "run_receipt": args.output_dir.as_posix()}, indent=2))
        return 0 if receipt["result"] == "PASS" else 1
    except (V4PilotError, V3.PilotError, OSError, ValueError) as exc:
        ports_opened: list[str] = []
        if args.execute_authorized_v4:
            gate_failure_path = args.output_dir / "execution-gate-failure.json"
            run_path = args.output_dir / "run-receipt.json"
            try:
                if run_path.is_file():
                    run_report = json.loads(run_path.read_text(encoding="utf-8"))
                    ports_opened = [RECEIVER_PORT]
                    if run_report.get("source_port_opened"):
                        ports_opened.append(SOURCE_PORT)
                elif gate_failure_path.is_file():
                    gate_report = json.loads(gate_failure_path.read_text(encoding="utf-8"))
                    if gate_report.get("receiver_port_opened"):
                        ports_opened.append(RECEIVER_PORT)
                    if gate_report.get("source_port_open_attempted"):
                        ports_opened.append(SOURCE_PORT)
            except (OSError, json.JSONDecodeError):
                ports_opened = []
        print(json.dumps({
            "result": "BLOCKED_OR_FAIL",
            "error": f"{type(exc).__name__}: {exc}",
            "hardware_access": ports_opened,
            "rf_transmission_claim": "not independently available in this failure summary; inspect the run or gate-failure receipt",
        }, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
