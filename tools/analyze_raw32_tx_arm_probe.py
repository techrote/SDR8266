#!/usr/bin/env python3
"""Independently replay and disposition one TX ARM serial-capture receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266 import raw32_tx_arm_probe as method  # noqa: E402
from sdr8266.serial_byte_capture import (  # noqa: E402
    SERIAL_LINE_CAPTURE_SCHEMA,
    SerialLineCapture,
    SerialReadChunk,
)
from preregister_raw32_tx_arm_probe import RESTORE_PROFILES  # noqa: E402
from run_raw32_tx_arm_probe import verify_plan  # noqa: E402


def _path(value: str | Path, label: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    candidate = candidate.resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return candidate


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object in {path}")
    return value


def _capture_from_receipt(value: Any, *, timeout_cap_s: float | None = None
                          ) -> tuple[SerialLineCapture, bool]:
    if not isinstance(value, dict):
        raise ValueError("serial capture receipt is not an object")
    if value.get("schema") != SERIAL_LINE_CAPTURE_SCHEMA:
        raise ValueError("serial capture receipt has an unsupported schema")
    try:
        data = bytes.fromhex(value.get("raw_bytes_hex", ""))
        trailing = bytes.fromhex(value.get("trailing_bytes_hex", ""))
        maximum = value.get("max_bytes")
        maximum_valid = (isinstance(maximum, int) and not isinstance(maximum, bool) and
                         maximum > 0)
        chunk_values = value.get("chunks", [])
        if not isinstance(chunk_values, list):
            raise TypeError("chunks must be a list")
        chunks: list[SerialReadChunk] = []
        chunk_data_parts: list[bytes] = []
        chunk_valid = True
        prior_complete_ns: int | None = None
        empty_chunk_times: list[int] = []
        observed_chunk_bytes = 0
        for item in chunk_values:
            if not isinstance(item, dict):
                chunk_valid = False
                continue
            chunk_bytes = bytes.fromhex(item.get("data_hex", ""))
            requested = item.get("requested_bytes")
            timeout_applied = item.get("timeout_s_applied")
            chunk_start = item.get("start_monotonic_ns")
            chunk_complete = item.get("complete_monotonic_ns")
            read_source = item.get("read_source")
            if (not isinstance(requested, int) or isinstance(requested, bool) or requested < 1 or
                    not maximum_valid or requested > maximum - observed_chunk_bytes or
                    not isinstance(timeout_applied, (int, float)) or
                    isinstance(timeout_applied, bool) or
                    not math.isfinite(float(timeout_applied)) or timeout_applied < 0 or
                    (timeout_cap_s is not None and timeout_applied > timeout_cap_s + 1e-9) or
                    read_source not in {"serial", "replay-buffer"} or
                    not isinstance(chunk_start, int) or isinstance(chunk_start, bool) or
                    not isinstance(chunk_complete, int) or isinstance(chunk_complete, bool) or
                    chunk_start > chunk_complete or len(chunk_bytes) > requested or
                    (prior_complete_ns is not None and prior_complete_ns > chunk_start)):
                chunk_valid = False
            if (isinstance(chunk_start, int) and not isinstance(chunk_start, bool) and
                    isinstance(chunk_complete, int) and not isinstance(chunk_complete, bool)):
                prior_complete_ns = chunk_complete
            if not chunk_bytes and isinstance(chunk_complete, int):
                empty_chunk_times.append(chunk_complete)
            chunks.append(SerialReadChunk(
                data=chunk_bytes,
                requested_bytes=requested if isinstance(requested, int) else 0,
                timeout_s_applied=float(timeout_applied)
                if isinstance(timeout_applied, (int, float)) else 0.0,
                start_monotonic_ns=chunk_start if isinstance(chunk_start, int) else 0,
                complete_monotonic_ns=chunk_complete if isinstance(chunk_complete, int) else 0,
                read_source=read_source if isinstance(read_source, str) else "invalid",
            ))
            chunk_data_parts.append(chunk_bytes)
            observed_chunk_bytes += len(chunk_bytes)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"serial capture contains invalid hex data: {exc}") from exc
    started = value.get("started_monotonic_ns")
    completed = value.get("completed_monotonic_ns")
    deadline = value.get("deadline_monotonic_ns")
    reason = value.get("completion_reason")
    terminator = value.get("terminator")
    empty_observed = value.get("empty_read_observed")
    empty_at = value.get("empty_read_monotonic_ns")
    time_fields_valid = all(isinstance(item, int) and not isinstance(item, bool)
                            for item in (started, completed, deadline))
    timing_valid = bool(
        time_fields_valid and started <= completed and started <= deadline and
        (not chunks or (started <= chunks[0].start_monotonic_ns and
                        chunks[-1].complete_monotonic_ns <= completed)))
    raw_length = value.get("raw_bytes_length")
    bytes_valid = (
        isinstance(raw_length, int) and not isinstance(raw_length, bool) and
        len(data) == raw_length and
        data + trailing == b"".join(chunk_data_parts) and
        len(data) <= maximum if maximum_valid else False)
    terminator_bytes_valid = (
        (terminator == "CRLF" and data.endswith(b"\r\n")) or
        (terminator == "CR" and data.endswith(b"\r") and not data.endswith(b"\r\n")) or
        (terminator == "LF" and data.endswith(b"\n") and not data.endswith(b"\r\n")) or
        (terminator is None and not data.endswith(b"\n"))
    )
    empty_valid = (
        isinstance(empty_observed, bool) and empty_observed == bool(empty_chunk_times) and
        ((empty_observed and empty_at == empty_chunk_times[0] and len(empty_chunk_times) == 1) or
         (not empty_observed and empty_at is None)))
    completion_valid = isinstance(reason, str) and (
        (reason == "terminator" and terminator is not None) or
        (reason in {"empty-read", "deadline", "max-bytes"} and terminator is None))
    if reason == "max-bytes":
        completion_valid = completion_valid and maximum_valid and len(data) == maximum
    if reason == "empty-read":
        completion_valid = completion_valid and empty_observed is True
    chunk_list_valid = bool(chunks) or (
        reason == "deadline" and not data and not trailing and not empty_chunk_times)
    consistent = bool(
        chunk_valid and chunk_list_valid and timing_valid and bytes_valid and
        terminator_bytes_valid and empty_valid and completion_valid)
    capture = SerialLineCapture(
        data=data,
        trailing_bytes=trailing,
        chunks=tuple(chunks),
        terminator=terminator,
        completion_reason=reason,
        empty_read_observed=empty_observed is True,
        empty_read_monotonic_ns=empty_at,
        started_monotonic_ns=started if isinstance(started, int) else 0,
        completed_monotonic_ns=completed if isinstance(completed, int) else 0,
        deadline_monotonic_ns=deadline if isinstance(deadline, int) else 0,
        max_bytes=maximum if maximum_valid else 0,
    )
    return capture, consistent


def _missing_capture() -> SerialLineCapture:
    return SerialLineCapture(
        data=b"", trailing_bytes=b"", chunks=(), terminator=None,
        completion_reason="empty-read", empty_read_observed=False,
        empty_read_monotonic_ns=None, started_monotonic_ns=0,
        completed_monotonic_ns=0, deadline_monotonic_ns=0, max_bytes=1)


def _command_write_ok(entry: Any, expected: bytes) -> bool:
    if not isinstance(entry, dict):
        return False
    start = entry.get("write_start_monotonic_ns")
    complete = entry.get("write_complete_monotonic_ns")
    written = entry.get("bytes_written")
    common_valid = (
        entry.get("command_ascii") == expected.decode("ascii") and
        entry.get("command_hex") == expected.hex().upper() and
        entry.get("bytes_requested") == len(expected) and
        written == len(expected) and entry.get("write_result") == "PASS" and
        isinstance(start, int) and not isinstance(start, bool) and
        isinstance(complete, int) and not isinstance(complete, bool) and start <= complete)
    if not common_valid:
        return False
    if expected == method.ARM_COMMAND:
        guard = entry.get("pre_write_guard")
        return (
            entry.get("pre_write_guard_passed") is True and
            _buffer_check_passes(guard) and
            guard.get("observed_monotonic_ns") <= start)
    return True


def _arm_pre_write_guard_matches(protocol: Any, arm_entry: Any) -> bool:
    if not isinstance(protocol, dict) or not isinstance(arm_entry, dict):
        return False
    embedded = arm_entry.get("pre_write_guard")
    recorded = protocol.get("pre_arm_buffer_state_immediately_before_write")
    start = arm_entry.get("write_start_monotonic_ns")
    return (
        arm_entry.get("pre_write_guard_passed") is True and
        isinstance(embedded, dict) and embedded == recorded and
        _buffer_check_passes(embedded) and
        isinstance(start, int) and not isinstance(start, bool) and
        embedded.get("observed_monotonic_ns") <= start)


def _tx_off_helper_report_passes(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    attempts = value.get("stop_command_attempt_count")
    if (value.get("result") != "PASS" or value.get("radio_off_verified") is not True or
            not isinstance(attempts, int) or isinstance(attempts, bool) or
            not 1 <= attempts <= method.SAFE_OFF_HELPER_ESTOP_MAX_WRITES):
        return False
    try:
        fields = method.parse_fields(value.get("stop_response"), "TX_STOPPED ")
    except (TypeError, ValueError):
        return False
    if (not all(fields.get(key) == expected
                for key, expected in method.STOP_SAFE_FIELDS.items()) or
            value.get("stop_fields") != fields):
        return False
    info = value.get("final_info")
    if not isinstance(info, dict):
        return False
    return (
        info.get("type") == "info" and info.get("firmware") == method.TARGET_FIRMWARE and
        info.get("version") == method.TARGET_VERSION and info.get("protocol") == 1 and
        info.get("chip") == "ESP8266EX" and info.get("cpu_mhz") == 80 and
        info.get("flash_bytes") == 4_194_304 and info.get("radio") == "off" and
        info.get("channel") == 0 and info.get("center_mhz") == 0 and
        info.get("tx_pll_offset_units") == 0 and
        all(info.get(key) is True for key in (
            "shutdown_checks_passed", "tone_gate_off_readback", "pbus_teardown_ok",
            "manual_mode_off_readback", "wifi_off_readback", "tx_clock_disable_issued")) and
        info.get("tx_clock_readback") is False and
        info.get("tx_clock_readback_available") is False)


def _restore_guard_passes(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    if value.get("guard_kind") == "tx024-estop":
        return _tx_off_helper_report_passes(value)
    if value.get("guard_kind") != "already-restored-tx018-status":
        return False
    info = value.get("final_info")
    if not isinstance(info, dict):
        return False
    return (
        value.get("result") == "PASS" and value.get("action") == "status" and
        value.get("stop_command_attempt_count") == 0 and
        value.get("radio_off_verified") is True and
        value.get("shutdown_checks_passed") is True and
        info.get("type") == "info" and
        info.get("firmware") == "sdr8266-tx-fixed-2412" and
        info.get("version") == "0.1.18" and info.get("protocol") == 1 and
        info.get("chip") == "ESP8266EX" and info.get("cpu_mhz") == 80 and
        info.get("flash_bytes") == 4_194_304 and info.get("radio") == "off" and
        info.get("channel") == 0 and info.get("center_mhz") == 0 and
        info.get("tx_pll_offset_units") == 0 and
        all(info.get(key) is True for key in (
            "shutdown_checks_passed", "tone_gate_off_readback", "pbus_teardown_ok",
            "manual_mode_off_readback", "wifi_off_readback", "tx_clock_disable_issued")) and
        info.get("tx_clock_readback") is False and
        info.get("tx_clock_readback_available") is False)


def _capture_order_ok(capture: Any, previous_write: Any,
                      next_write: Any = None, *, timeout_s: float,
                      exact_deadline: bool = True) -> bool:
    if not isinstance(capture, dict) or not isinstance(previous_write, dict):
        return False
    started = capture.get("started_monotonic_ns")
    completed = capture.get("completed_monotonic_ns")
    deadline = capture.get("deadline_monotonic_ns")
    write_complete = previous_write.get("write_complete_monotonic_ns")
    next_start = next_write.get("write_start_monotonic_ns") if isinstance(next_write, dict) else None
    values = (started, completed, deadline, write_complete)
    if any(not isinstance(item, int) or isinstance(item, bool) for item in values):
        return False
    capture_budget = deadline - started
    maximum_budget = int(timeout_s * 1_000_000_000)
    return (
        write_complete <= started <= completed <= deadline +
        method.CAPTURE_DEADLINE_OVERRUN_TOLERANCE_NS and
        capture_budget > 0 and capture_budget <= maximum_budget and
        (not exact_deadline or capture_budget == maximum_budget) and
        (next_start is None or (
            isinstance(next_start, int) and not isinstance(next_start, bool) and
            completed <= next_start))
    )


def _response_order_ok(response: Any, previous_write: Any, next_write: Any = None,
                       *, timeout_s: float) -> bool:
    if not isinstance(response, dict) or not isinstance(response.get("lines"), list):
        return False
    lines = response["lines"]
    if not lines:
        return False
    prior_complete: int | None = None
    for line in lines:
        if not _capture_order_ok(
                line, previous_write, next_write, timeout_s=timeout_s,
                exact_deadline=False):
            return False
        started = line.get("started_monotonic_ns")
        completed = line.get("completed_monotonic_ns")
        if prior_complete is not None and prior_complete > started:
            return False
        prior_complete = completed
    return True


def _command_writes_ordered(writes: Any) -> bool:
    if not isinstance(writes, list) or not writes:
        return False
    prior_complete: int | None = None
    for entry in writes:
        if not isinstance(entry, dict):
            return False
        try:
            raw = bytes.fromhex(entry.get("command_hex", ""))
        except (TypeError, ValueError):
            return False
        if not _command_write_ok(entry, raw):
            return False
        start = entry.get("write_start_monotonic_ns")
        complete = entry.get("write_complete_monotonic_ns")
        if prior_complete is not None and prior_complete > start:
            return False
        prior_complete = complete
    return True


def _arm_response_timing(capture: SerialLineCapture,
                         arm_write_complete_ns: Any) -> dict[str, Any]:
    first_data_chunk = next((chunk for chunk in capture.chunks if chunk.data), None)
    first_chunk_complete_ns = (first_data_chunk.complete_monotonic_ns
                               if first_data_chunk is not None else None)
    capture_end_latency = (
        capture.completed_monotonic_ns - arm_write_complete_ns
        if isinstance(arm_write_complete_ns, int) and not isinstance(arm_write_complete_ns, bool)
        else None)
    first_chunk_latency = (
        first_chunk_complete_ns - arm_write_complete_ns
        if isinstance(first_chunk_complete_ns, int) and isinstance(arm_write_complete_ns, int) and
        not isinstance(arm_write_complete_ns, bool) else None)
    line_completion_latency = capture_end_latency if capture.complete_line else None
    previous_timeout_ns = int(method.PRIOR_HOST_READ_TIMEOUT_S * 1_000_000_000)
    prefix_waits: list[int] = []
    post_prefix_serial_waits: list[int] = []
    post_prefix_nonempty_serial_waits: list[int] = []
    bytes_seen = bytearray()
    historical_prefix_observed = False
    historical_prefix_and_remainder_shared_chunk = False
    post_prefix_serial_read_observed = False
    post_prefix_nonempty_serial_read_observed = False
    post_prefix_empty_serial_read_observed = False
    first_post_prefix_serial_read_was_empty: bool | None = None
    for chunk in capture.chunks:
        wait_ns = max(0, chunk.complete_monotonic_ns - chunk.start_monotonic_ns)
        if chunk.read_source == "serial":
            prefix_start = bytes_seen.find(method.HISTORICAL_PARTIAL_ARM_PREFIX)
            if prefix_start >= 0:
                historical_prefix_observed = True
                post_prefix_serial_read_observed = True
                post_prefix_serial_waits.append(wait_ns)
                if first_post_prefix_serial_read_was_empty is None:
                    first_post_prefix_serial_read_was_empty = not bool(chunk.data)
                if chunk.data:
                    post_prefix_nonempty_serial_read_observed = True
                    post_prefix_nonempty_serial_waits.append(wait_ns)
                else:
                    post_prefix_empty_serial_read_observed = True
            else:
                combined = bytes_seen + chunk.data
                prefix_start = combined.find(method.HISTORICAL_PARTIAL_ARM_PREFIX)
                if prefix_start >= 0:
                    historical_prefix_observed = True
                    prefix_end = prefix_start + len(method.HISTORICAL_PARTIAL_ARM_PREFIX)
                    historical_prefix_and_remainder_shared_chunk = (
                        prefix_end <= len(combined) and len(combined) > prefix_end)
        if (chunk.read_source == "serial" and bytes_seen.startswith(b"TX_ARMED ") and
                len(bytes_seen) >= len(b"TX_ARMED ")):
            prefix_waits.append(wait_ns)
        bytes_seen.extend(chunk.data)
    max_prefix_wait_ns = max(prefix_waits) if prefix_waits else None
    first_post_prefix_serial_wait_ns = (
        post_prefix_serial_waits[0] if post_prefix_serial_waits else None)
    first_post_prefix_nonempty_serial_wait_ns = (
        post_prefix_nonempty_serial_waits[0]
        if post_prefix_nonempty_serial_waits else None)
    if not historical_prefix_observed:
        prefix_timing_status = "HISTORICAL_PREFIX_NOT_OBSERVED"
    elif historical_prefix_and_remainder_shared_chunk:
        prefix_timing_status = (
            "PREFIX_AND_REMAINDER_SHARED_SERIAL_CHUNK; later reads do not measure inter-byte wait")
    elif post_prefix_empty_serial_read_observed and not post_prefix_nonempty_serial_read_observed:
        prefix_timing_status = "EMPTY_POST_PREFIX_SERIAL_READ_OBSERVED"
    elif post_prefix_serial_read_observed:
        prefix_timing_status = "POST_PREFIX_SERIAL_READ_OBSERVED"
    else:
        prefix_timing_status = "NO_POST_PREFIX_SERIAL_READ_OBSERVED"
    return {
        "first_nonempty_chunk_read_completion_after_arm_write_ns": first_chunk_latency,
        "first_nonempty_chunk_read_source": (
            first_data_chunk.read_source if first_data_chunk is not None else None),
        "complete_line_after_arm_write_ns": line_completion_latency,
        "capture_end_after_arm_write_ns": capture_end_latency,
        "capture_total_deadline_ns": int(method.ARM_RESPONSE_TIMEOUT_S * 1_000_000_000),
        "prior_host_per_read_timeout_ns": previous_timeout_ns,
        "first_chunk_completion_elapsed_exceeds_prior_read_timeout": (
            first_chunk_latency is not None and first_chunk_latency > previous_timeout_ns),
        "max_read_wait_after_arm_prefix_ns": max_prefix_wait_ns,
        "first_post_prefix_serial_read_wait_ns": first_post_prefix_serial_wait_ns,
        "first_post_prefix_serial_read_was_empty":
            first_post_prefix_serial_read_was_empty,
        "first_post_prefix_nonempty_serial_read_wait_ns":
            first_post_prefix_nonempty_serial_wait_ns,
        "historical_prefix_observed": historical_prefix_observed,
        "historical_prefix_and_remainder_shared_serial_chunk":
            historical_prefix_and_remainder_shared_chunk,
        "post_prefix_serial_read_observed": post_prefix_serial_read_observed,
        "post_prefix_nonempty_serial_read_observed":
            post_prefix_nonempty_serial_read_observed,
        "post_prefix_empty_serial_read_observed": post_prefix_empty_serial_read_observed,
        "historical_prefix_timing_status": prefix_timing_status,
        "read_wait_after_historical_partial_prefix_exceeds_prior_timeout": (
            not historical_prefix_and_remainder_shared_chunk and
            first_post_prefix_nonempty_serial_wait_ns is not None and
            first_post_prefix_nonempty_serial_wait_ns > previous_timeout_ns),
        "timeout_comparison_interpretation": (
            "Host read-call brackets are retained; a batched chunk can contain multiple "
            "bytes, so this does not measure individual byte arrival. The first nonempty "
            "serial read after the prefix reports only that read's wait. If prefix and "
            "remainder shared a chunk, later reads are not interpreted as their inter-byte delay."),
        "capture_completion_reason": capture.completion_reason,
        "complete_line": capture.complete_line,
        "timing_basis": method.procedure_manifest()["serial_timing_basis"],
        "claim": "host serial response timing only; not an RF event or shared sample clock",
    }


def _replay_info_response(response: Any, version: str) -> tuple[dict[str, Any] | None, bool]:
    if not isinstance(response, dict) or response.get("result") != "PASS":
        return None, False
    lines = response.get("lines")
    if not isinstance(lines, list):
        return None, False
    all_valid = True
    for line in lines:
        try:
            capture, valid = _capture_from_receipt(
                line, timeout_cap_s=method.INFO_CAPTURE_PORT_TIMEOUT_S)
            all_valid = all_valid and valid
            if not valid:
                continue
            info = method.parse_info_capture(capture)
        except (ValueError, TypeError):
            continue
        if info.get("type") == "info":
            return info, all_valid and method.tx_info_safe_off(info, version=version)
    return None, False


def _buffer_check_passes(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    pushback = value.get("pushback_bytes")
    driver = value.get("serial_driver_bytes_waiting")
    total = value.get("total_observed_bytes_waiting")
    observed = value.get("observed_monotonic_ns")
    return (
        all(isinstance(count, int) and not isinstance(count, bool) and count >= 0
            for count in (pushback, driver, total)) and
        total == pushback + driver and pushback == driver == total == 0 and
        isinstance(observed, int) and not isinstance(observed, bool) and
        value.get("scope") == (
            "instantaneous host queue check; bytes arriving afterward are not covered"))


def _restoration_choice(plan: dict[str, Any], run: dict[str, Any]
                        ) -> tuple[dict[str, Any], Path | None, bool]:
    output_root = _path(plan["outputs"]["root"], "ARM probe output root")
    main_path = _path(plan["outputs"]["restoration"], "restoration receipt")
    main = _read_json(main_path) if main_path.is_file() else run.get("restoration", {})
    main_file_matches = (main_path.is_file() and
                         run.get("restoration") == _read_json(main_path))
    chosen, chosen_path = main, main_path if main_path.is_file() else None
    recovery_valid = True
    recoveries = run.get("manual_recoveries", [])
    if not isinstance(recoveries, list):
        return chosen, chosen_path, False
    passed_recoveries: list[tuple[dict[str, Any], Path]] = []
    for item in recoveries:
        if not isinstance(item, dict) or not isinstance(item.get("file"), str):
            recovery_valid = False
            continue
        try:
            path = _path(item["file"], "manual recovery receipt")
        except ValueError:
            recovery_valid = False
            continue
        if not path.is_relative_to(output_root) or not path.is_file():
            recovery_valid = False
            continue
        if _sha256(path) != item.get("sha256"):
            recovery_valid = False
            continue
        receipt = _read_json(path)
        if receipt.get("result") != item.get("result"):
            recovery_valid = False
            continue
        if receipt.get("result") == "PASS":
            passed_recoveries.append((receipt, path))
    if passed_recoveries:
        chosen, chosen_path = passed_recoveries[-1]
        return chosen, chosen_path, recovery_valid
    return chosen, chosen_path, recovery_valid and main_file_matches


def analyze(plan_path: Path, run_path: Path) -> dict[str, Any]:
    plan_path = _path(plan_path, "diagnostic plan")
    run_path = _path(run_path, "diagnostic run receipt")
    plan, plan_hash = verify_plan(plan_path, require_fresh_preflight=False)
    run = _read_json(run_path)
    if (run.get("schema") != method.RUN_SCHEMA or
            run.get("preregistration_sha256") != plan_hash or
            run.get("preregistration_file") != plan_path.relative_to(ROOT).as_posix() or
            plan.get("outputs", {}).get("run") != run_path.relative_to(ROOT).as_posix()):
        raise ValueError("run receipt is not bound to this exact frozen plan and output path")
    protocol = run.get("protocol", {})
    if not isinstance(protocol, dict):
        protocol = {}
    try:
        arm_capture, arm_integrity = _capture_from_receipt(
            protocol.get("arm_capture"), timeout_cap_s=method.ARM_CAPTURE_PORT_TIMEOUT_S)
    except (ValueError, TypeError):
        arm_capture, arm_integrity = _missing_capture(), False
    arm_replay = method.classify_arm_capture(arm_capture)
    arm_logged = protocol.get("arm_classification")
    arm_classification_matches = arm_replay == arm_logged
    try:
        stop_capture, stop_integrity = _capture_from_receipt(
            protocol.get("stop_capture"), timeout_cap_s=method.STOP_CAPTURE_PORT_TIMEOUT_S)
        stop_replay_pass, stop_fields, stop_error = method.stop_capture_passes(stop_capture)
    except (ValueError, TypeError):
        stop_capture, stop_integrity = _missing_capture(), False
        stop_replay_pass, stop_fields, stop_error = False, None, "stop capture receipt is invalid"

    writes = protocol.get("command_writes", [])
    if not isinstance(writes, list):
        writes = []
    command_ascii = [item.get("command_ascii") for item in writes if isinstance(item, dict)]
    command_bytes: list[bytes] = []
    command_log_valid = len(command_ascii) == len(writes)
    for item in writes:
        try:
            raw = bytes.fromhex(item.get("command_hex", ""))
        except (AttributeError, TypeError, ValueError):
            command_log_valid = False
            continue
        if raw.decode("ascii", errors="replace") != item.get("command_ascii"):
            command_log_valid = False
        command_bytes.append(raw)
    no_start = (
        run.get("start_command_count") == 0 and
        run.get("start_command_sent") is False and
        run.get("commanded_rf_burst") is False and
        protocol.get("start_command_count") == 0 and
        protocol.get("no_tx_start_gate") is True and
        not any(value.startswith("TX START") for value in command_ascii
                if isinstance(value, str)) and
        not any(raw.startswith(b"TX START") for raw in command_bytes)
    )
    arm_entries = [item for item in writes if isinstance(item, dict) and (
        item.get("command_ascii") == method.ARM_COMMAND.decode("ascii") or
        item.get("command_hex") == method.ARM_COMMAND.hex().upper())]
    arm_pre_write_guard_matches = (
        len(arm_entries) == 1 and
        _arm_pre_write_guard_matches(protocol, arm_entries[0]))
    arm_command_exactly_once = (
        run.get("arm_command_count") == 1 and protocol.get("arm_command_count") == 1 and
        len(arm_entries) == 1 and _command_write_ok(arm_entries[0], method.ARM_COMMAND) and
        protocol.get("arm_write_passed") is True)
    expected_sequence = [b"INFO\n", method.ARM_COMMAND, method.ESTOP_COMMAND, b"INFO\n"]
    sequence_matches = command_log_valid and command_bytes == expected_sequence
    normal_estop_exactly_once = (
        protocol.get("normal_estop_command_count") == 1 and
        sum(raw == method.ESTOP_COMMAND for raw in command_bytes) == 1 and
        len(writes) == 4 and _command_write_ok(writes[0], b"INFO\n") and
        _command_write_ok(writes[1], method.ARM_COMMAND) and
        _command_write_ok(writes[2], method.ESTOP_COMMAND) and
        _command_write_ok(writes[3], b"INFO\n"))
    pre_info, pre_info_safe = _replay_info_response(
        protocol.get("pre_arm_info"), method.TARGET_VERSION)
    post_info, post_info_safe = _replay_info_response(
        protocol.get("post_stop_info"), method.TARGET_VERSION)
    pre_info_buffer_clear = _buffer_check_passes(
        protocol.get("pre_arm_buffer_state_after_info")) and _buffer_check_passes(
            protocol.get("pre_arm_buffer_state_immediately_before_write"))
    post_info_buffer_clear = _buffer_check_passes(
        protocol.get("post_stop_buffer_state_after_info"))
    timeout_policy = protocol.get("serial_timeout_policy", {})
    timeout_policy_valid = (
        timeout_policy.get("connect_timeout_s") == method.SERIAL_CONNECT_TIMEOUT_S and
        timeout_policy.get("info_total_and_per_read_timeout_s") ==
            method.INFO_RESPONSE_TIMEOUT_S and
        timeout_policy.get("arm_total_timeout_s") == method.ARM_RESPONSE_TIMEOUT_S and
        timeout_policy.get("arm_per_read_timeout_s") == method.ARM_CAPTURE_PORT_TIMEOUT_S and
        timeout_policy.get("stop_total_timeout_s") == method.STOP_RESPONSE_TIMEOUT_S and
        timeout_policy.get("stop_per_read_timeout_s") == method.STOP_CAPTURE_PORT_TIMEOUT_S and
        timeout_policy.get("port_timeout_before_arm_capture_s") ==
            method.SERIAL_CONNECT_TIMEOUT_S and
        timeout_policy.get("port_timeout_restored_after_arm_capture_s") ==
            method.SERIAL_CONNECT_TIMEOUT_S and
        timeout_policy.get("port_timeout_before_stop_capture_s") ==
            method.SERIAL_CONNECT_TIMEOUT_S and
        timeout_policy.get("port_timeout_restored_after_stop_capture_s") ==
            method.SERIAL_CONNECT_TIMEOUT_S)
    arm_write_complete = (arm_entries[0].get("write_complete_monotonic_ns")
                          if len(arm_entries) == 1 else None)
    response_timing = _arm_response_timing(arm_capture, arm_write_complete)
    capture_validity: list[bool] = []
    for key in ("boot_capture", "arm_capture", "stop_capture"):
        try:
            timeout_cap = {
                "boot_capture": 0.1,
                "arm_capture": method.ARM_CAPTURE_PORT_TIMEOUT_S,
                "stop_capture": method.STOP_CAPTURE_PORT_TIMEOUT_S,
            }[key]
            _capture, valid = _capture_from_receipt(
                protocol.get(key), timeout_cap_s=timeout_cap)
        except (ValueError, TypeError):
            valid = False
        capture_validity.append(valid)
    for key in ("pre_arm_info", "post_stop_info"):
        response = protocol.get(key)
        lines = response.get("lines", []) if isinstance(response, dict) else []
        if not isinstance(lines, list) or not lines:
            capture_validity.append(False)
            continue
        for line in lines:
            try:
                _capture, valid = _capture_from_receipt(
                    line, timeout_cap_s=method.INFO_CAPTURE_PORT_TIMEOUT_S)
            except (ValueError, TypeError):
                valid = False
            capture_validity.append(valid)
    all_capture_metadata_valid = bool(capture_validity) and all(capture_validity)

    installation_path = _path(plan["outputs"]["installation"], "installation receipt")
    target_status = _read_json(installation_path) if installation_path.is_file() else {}
    target_flash = target_status.get("boards", {}).get("B", {})
    installed_safe_off = target_flash.get("target_status", {})
    installed_safe_off_pass = _tx_off_helper_report_passes(installed_safe_off)
    source_artifact = plan["artifacts"]["source_target"]
    target_installation = (
        target_status.get("result") == "PASS" and
        target_flash.get("result") == "PASS" and
        target_flash.get("flash", {}).get("readback_sha256_check") == "PASS" and
        target_flash.get("flash", {}).get("readback", {}).get("readback_sha256") ==
            source_artifact.get("image_sha256") and
        target_flash.get("flash", {}).get("readback", {}).get("readback_bytes") ==
            source_artifact.get("image_bytes") and installed_safe_off_pass)

    restoration, restoration_path, restoration_receipts_valid = _restoration_choice(plan, run)
    restore_b = restoration.get("restored_B", {})
    restore_artifact = plan["artifacts"]["restore_B"]
    restore_flash = restore_b.get("image", {})
    postflight = restoration.get("postflight", {})
    postflight_collection_ok = False
    collection_ref = postflight.get("collection_file")
    if isinstance(collection_ref, str):
        try:
            collection_path = _path(collection_ref, "restoration postflight collection")
            collection = _read_json(collection_path)
            identities = {alias: plan["boards"][alias]["usb_identity_sha256"] for alias in "ABC"}
            receipt_names = collection.get("receipts", {})
            per_board_postflight = {}
            for alias in "ABC":
                receipt_name = receipt_names.get(alias)
                if not isinstance(receipt_name, str) or Path(receipt_name).name != receipt_name:
                    per_board_postflight[alias] = False
                    continue
                board_receipt = _read_json(collection_path.parent / receipt_name)
                safe_receipt = board_receipt.get("preflight_safe_off", {})
                safe_status = safe_receipt.get("status", {})
                safe_attempts = safe_receipt.get("attempts", [])
                info = board_receipt.get("firmware", {})
                safe_info = safe_status.get("firmware", {})
                profile = RESTORE_PROFILES[alias]
                common = (
                    board_receipt.get("result") == "PASS" and
                    board_receipt.get("device_alias") == f"Board {alias}" and
                    str(board_receipt.get("usb_identity_sha256", "")).upper() ==
                    str(identities[alias]).upper() and
                    board_receipt.get("radio_off_verified_at_collection_end") is True and
                    safe_receipt.get("result") == "PASS" and
                    safe_receipt.get("radio_off_verified") is True and
                    isinstance(safe_attempts, list) and 1 <= len(safe_attempts) <=
                        method.POSTFLIGHT_ESTOP_MAX_WRITES and
                    info.get("firmware") == profile[0] and info.get("version") == profile[1] and
                    info.get("chip") == "ESP8266EX" and info.get("cpu_mhz") == profile[2] and
                    info.get("radio") == "off" and info.get("channel") == 0 and
                    safe_info.get("firmware") == profile[0] and
                    safe_info.get("version") == profile[1] and
                    safe_info.get("chip") == "ESP8266EX" and
                    safe_info.get("cpu_mhz") == profile[2] and safe_info.get("radio") == "off" and
                    board_receipt.get("host_serial", {}).get("baud") == profile[3])
                if alias == "B":
                    specific = (
                        info.get("center_mhz") == 0 and
                        info.get("tx_pll_offset_units") == 0 and
                        info.get("tone_gate_off_readback") is True and
                        info.get("tx_clock_readback") is False and
                        info.get("shutdown_checks_passed") is True and
                        safe_info.get("center_mhz") == 0 and
                        safe_info.get("tx_pll_offset_units") == 0 and
                        safe_info.get("tone_gate_off_readback") is True and
                        safe_info.get("tx_clock_readback") is False and
                        safe_info.get("shutdown_checks_passed") is True and
                        safe_status.get("shutdown_checks_passed") is True and
                        board_receipt.get("shutdown_checks_passed") is True)
                else:
                    specific = (
                        info.get("rx_pll_offset_units") == 0 and
                        info.get("map_safe") is True and safe_info.get("rx_pll_offset_units") == 0 and
                        safe_info.get("map_safe") is True and safe_status.get("centered") is True)
                per_board_postflight[alias] = bool(common and specific)
            postflight_collection_ok = (
                collection_path.is_relative_to(_path(plan["outputs"]["root"], "output root")) and
                _sha256(collection_path) == postflight.get("collection_sha256") and
                collection.get("result") == "PASS" and
                collection.get("all_devices_radio_off_verified") is True and
                collection.get("preflight_profiles_passed") is True and
                {alias: str(collection.get("usb_identity_sha256_by_alias", {}).get(alias, "")).upper()
                 for alias in "ABC"} ==
                {alias: str(identity).upper() for alias, identity in identities.items()} and
                all(per_board_postflight.values()))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            postflight_collection_ok = False
    pre_restore_guard = restoration.get("target_safe_off_before_restore", {})
    pre_restore_guard_pass = _restore_guard_passes(pre_restore_guard)
    restore_pass = (
        restoration_receipts_valid and restoration.get("result") == "PASS" and
        pre_restore_guard_pass and
        restore_b.get("result") == "PASS" and
        restore_flash.get("readback_sha256_check") == "PASS" and
        restore_flash.get("readback", {}).get("readback_sha256") ==
            restore_artifact.get("image_sha256") and
        restore_flash.get("readback", {}).get("readback_bytes") ==
            restore_artifact.get("image_bytes") and
        postflight.get("result") == "PASS" and
        postflight.get("identity_match") is True and
        postflight.get("all_devices_radio_off_verified") is True and
        postflight.get("profiles_passed") is True and postflight_collection_ok)
    stop_off = (
        stop_integrity and stop_replay_pass and
        protocol.get("stop_result") == "PASS" and post_info_safe and
        post_info_buffer_clear)
    recovery_stop = run.get("recovery_stop", {})
    recovery_stop_pass = _tx_off_helper_report_passes(recovery_stop)
    safe_off = stop_off or recovery_stop_pass
    command_writes_ordered = _command_writes_ordered(writes)
    time_order = (
        len(writes) == 4 and command_writes_ordered and
        _response_order_ok(protocol.get("pre_arm_info"), writes[0], writes[1],
                           timeout_s=method.INFO_RESPONSE_TIMEOUT_S) and
        _capture_order_ok(protocol.get("arm_capture"), writes[1], writes[2],
                          timeout_s=method.ARM_RESPONSE_TIMEOUT_S) and
        _capture_order_ok(protocol.get("stop_capture"), writes[2], writes[3],
                          timeout_s=method.STOP_RESPONSE_TIMEOUT_S) and
        _response_order_ok(protocol.get("post_stop_info"), writes[3],
                           timeout_s=method.INFO_RESPONSE_TIMEOUT_S))
    gates = {
        "target_installation_and_readback": "PASS" if target_installation else "FAIL",
        "one_exact_arm_command": "PASS" if arm_command_exactly_once else "FAIL",
        "pre_arm_queue_guard_bound_to_arm_write": "PASS"
            if arm_pre_write_guard_matches else "FAIL",
        "command_sequence_and_full_writes": "PASS" if sequence_matches and
            normal_estop_exactly_once and pre_info_safe and post_info_safe and
            pre_info_buffer_clear and post_info_buffer_clear else "FAIL",
        "raw_arm_response_integrity": "PASS" if arm_integrity and arm_classification_matches else "FAIL",
        "serial_capture_metadata_integrity": "PASS" if all_capture_metadata_valid else "FAIL",
        "command_and_response_time_order": "PASS" if time_order else "FAIL",
        "bounded_timeout_policy": "PASS" if timeout_policy_valid else "FAIL",
        "no_tx_start": "PASS" if no_start else "FAIL",
        "stop_and_live_safe_off": "PASS" if safe_off else "FAIL",
        "exact_restore_and_all_board_radio_off": "PASS" if restore_pass else "FAIL",
    }
    complete_procedure = all(value == "PASS" for value in gates.values())
    return {
        "schema": method.ANALYSIS_SCHEMA,
        "result": "PASS" if complete_procedure else "FAIL",
        "scientific_disposition": "ONE_EVENT_DIAGNOSTIC; NO RELIABILITY ESTIMATE",
        "diagnostic_outcome": arm_replay.get("classification"),
        "arm_response_timing": response_timing,
        "gates": gates,
        "arm_response": arm_replay,
        "arm_response_record_matches_replay": arm_classification_matches,
        "stop_response": {
            "result": "PASS" if stop_off else "FAIL",
            "fields": stop_fields,
            "error": stop_error,
            "recovery_stop_used": recovery_stop_pass,
            "normal_estop_attempts": protocol.get("normal_estop_command_count"),
            "normal_estop_write_count_from_receipt": sum(
                1 for raw in command_bytes if raw == method.ESTOP_COMMAND),
            "post_stop_info_safe_off": post_info_safe,
        },
        "pre_arm_buffer_checks": {
            "after_info": protocol.get("pre_arm_buffer_state_after_info"),
            "immediately_before_write": protocol.get(
                "pre_arm_buffer_state_immediately_before_write"),
            "arm_entry_guard_matches_protocol_guard": arm_pre_write_guard_matches,
            "pass": pre_info_buffer_clear and arm_pre_write_guard_matches,
        },
        "post_stop_buffer_check": {
            "after_info": protocol.get("post_stop_buffer_state_after_info"),
            "pass": post_info_buffer_clear,
        },
        "counts": {
            "arm_commands": protocol.get("arm_command_count"),
            "start_commands": run.get("start_command_count"),
            "normal_estop_commands": protocol.get("normal_estop_command_count"),
            "recovery_estop_writes": recovery_stop.get("stop_command_attempt_count"),
            "restore_guard_estop_writes": (
                restoration.get("target_safe_off_before_restore", {}).get(
                    "stop_command_attempt_count")
                if isinstance(restoration.get("target_safe_off_before_restore"), dict) else None),
            "successful_active_rf_events": 0,
        },
        "binding": {
            "preregistration_file": plan_path.relative_to(ROOT).as_posix(),
            "preregistration_sha256": plan_hash,
            "run_file": run_path.relative_to(ROOT).as_posix(),
            "run_sha256": _sha256(run_path),
            "installation_sha256": _sha256(installation_path) if installation_path.is_file() else None,
            "restoration_file": (restoration_path.relative_to(ROOT).as_posix()
                                 if restoration_path is not None else None),
            "restoration_sha256": (_sha256(restoration_path)
                                   if restoration_path is not None and restoration_path.is_file()
                                   else None),
        },
        "limits": {
            "arm_response_timeout_s": method.ARM_RESPONSE_TIMEOUT_S,
            "arm_response_max_bytes": method.ARM_RESPONSE_MAX_BYTES,
            "prior_host_read_timeout_s": method.PRIOR_HOST_READ_TIMEOUT_S,
            "prior_host_read_timeout_scope": method.procedure_manifest()[
                "prior_host_timeout_scope"],
            "capture_deadline_overrun_tolerance_ns":
                method.CAPTURE_DEADLINE_OVERRUN_TOLERANCE_NS,
            "forbidden_tx_start": method.FORBIDDEN_START_COMMAND.decode("ascii").strip(),
            "sample_clock_calibration": "NOT-MEASURED",
            "rf_output_measurement": "NOT-MEASURED",
        },
    }


def _validate_output(plan_path: Path, plan: dict[str, Any], output_path: Path) -> Path:
    output = _path(output_path, "analysis output")
    expected = _path(plan.get("outputs", {}).get("analysis", ""), "frozen analysis output")
    if output != expected or expected.parent != plan_path.parent:
        raise ValueError("analysis output must use the exact path frozen in the plan")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    plan_path = _path(args.plan, "diagnostic plan")
    plan, _ = verify_plan(plan_path, require_fresh_preflight=False)
    output = _validate_output(plan_path, plan, args.output)
    result = analyze(plan_path, args.run)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"result": result["result"],
                      "diagnostic_outcome": result["diagnostic_outcome"],
                      "gates": result["gates"],
                      "output": output.relative_to(ROOT).as_posix()},
                     indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
