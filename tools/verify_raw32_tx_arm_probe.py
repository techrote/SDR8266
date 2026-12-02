#!/usr/bin/env python3
"""Independent standard-library verification of one saved TX ARM probe."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ARM = b"TX ARM LOW_POWER_ISM_2412\n"
ESTOP = b"TX ESTOP\n"
INFO = b"INFO\n"
START_PREFIX = b"TX START"
ARM_PREFIX = b"TX_ARMED "
STOP_PREFIX = b"TX_STOPPED "
CAPTURE_SCHEMA = "sdr8266-serial-line-capture/2"

ARM_FIELDS = {
    "channel": "1",
    "center_mhz": "2412",
    "tone_k": "0",
    "ask": "63",
    "apwr_code": "32",
    "arm_ms": "5000",
    "radio": "armed",
    "tx_clock_disable_issued": "1",
    "tx_clock_readback_available": "false",
    "arm_tone_register_readback": "0x00030400",
    "arm_tone_gate_off_readback": "1",
    "phy_xtal_selector_sampled": "1",
    "requested_offset_helper_called": "false",
}
STOP_FIELDS = {
    "reason": "emergency-stop",
    "radio": "off",
    "previous_active": "0",
    "previous_gate_active": "0",
    "tx_mode": "none",
    "shutdown_checks_passed": "1",
    "gate_off_readback": "1",
    "pbus_teardown_ok": "1",
    "manual_mode_off_readback": "1",
    "wifi_off_readback": "1",
    "tx_clock_disable_issued": "1",
    "tx_clock_readback": "false",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _repo_path(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} is missing")
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the repository")
    return path


def parse_fields(raw: bytes, prefix: bytes) -> dict[str, str]:
    """Parse a CR/LF-terminated ASCII key=value line without project imports."""
    if raw.endswith(b"\r\n"):
        line_bytes = raw[:-2]
    elif raw.endswith(b"\n") or raw.endswith(b"\r"):
        line_bytes = raw[:-1]
    else:
        raise ValueError("serial line has no CR/LF terminator")
    if not line_bytes.startswith(prefix):
        raise ValueError("serial line has an unexpected prefix")
    try:
        tokens = line_bytes[len(prefix):].decode("ascii").split()
    except UnicodeDecodeError as exc:
        raise ValueError("serial line is not ASCII") from exc
    fields: dict[str, str] = {}
    for token in tokens:
        key, separator, value = token.partition("=")
        if not separator or not key or not value or key in fields:
            raise ValueError("serial line has malformed or duplicate fields")
        fields[key] = value
    return fields


def capture_bytes(value: Any, *, label: str) -> tuple[bytes, bytes, list[dict[str, Any]]]:
    """Reconstruct capture bytes and independently check per-read bookkeeping."""
    if not isinstance(value, dict) or value.get("schema") != CAPTURE_SCHEMA:
        raise ValueError(f"{label} has an unsupported capture schema")
    try:
        raw = bytes.fromhex(value.get("raw_bytes_hex", ""))
        trailing = bytes.fromhex(value.get("trailing_bytes_hex", ""))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} has invalid hexadecimal data") from exc
    if value.get("raw_bytes_length") != len(raw):
        raise ValueError(f"{label} byte count does not match its raw payload")
    chunks = value.get("chunks")
    if not isinstance(chunks, list):
        raise ValueError(f"{label} chunks are missing")
    joined = bytearray()
    previous_completion: int | None = None
    for chunk in chunks:
        if not isinstance(chunk, dict):
            raise ValueError(f"{label} has a malformed chunk")
        try:
            data = bytes.fromhex(chunk.get("data_hex", ""))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} has invalid chunk data") from exc
        requested = chunk.get("requested_bytes")
        start = chunk.get("start_monotonic_ns")
        completion = chunk.get("complete_monotonic_ns")
        source = chunk.get("read_source")
        if (not isinstance(requested, int) or isinstance(requested, bool) or requested < 1 or
                len(data) > requested or source not in {"serial", "replay-buffer"} or
                not isinstance(start, int) or isinstance(start, bool) or
                not isinstance(completion, int) or isinstance(completion, bool) or
                start > completion or
                (previous_completion is not None and start < previous_completion)):
            raise ValueError(f"{label} chunk bounds or read order are invalid")
        joined.extend(data)
        previous_completion = completion
    if bytes(joined) != raw + trailing:
        raise ValueError(f"{label} chunks do not reconstruct raw and trailing bytes")
    return raw, trailing, chunks


def _capture_json_line(value: Any, *, label: str) -> dict[str, Any]:
    raw, _trailing, _chunks = capture_bytes(value, label=label)
    if raw.endswith(b"\r\n"):
        content = raw[:-2]
        expected_terminator = "CRLF"
    elif raw.endswith(b"\n"):
        content = raw[:-1]
        expected_terminator = "LF"
    elif raw.endswith(b"\r"):
        content = raw[:-1]
        expected_terminator = "CR"
    else:
        raise ValueError(f"{label} lacks a complete line terminator")
    if value.get("terminator") != expected_terminator or value.get("completion_reason") != "terminator":
        raise ValueError(f"{label} terminator metadata disagrees with its exact bytes")
    value = json.loads(content.decode("ascii"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} is not a JSON object")
    return value


def _json_response_lines(rows: Any, *, label: str) -> list[dict[str, Any]]:
    if not isinstance(rows, list):
        raise ValueError(f"{label} lines are missing")
    values: list[dict[str, Any]] = []
    payloads: list[bytes] = []
    suffixes: list[bytes] = []
    for index, row in enumerate(rows):
        raw, trailing, _chunks = capture_bytes(row, label=f"{label} line {index}")
        values.append(_capture_json_line(row, label=f"{label} line {index}"))
        payloads.append(raw)
        suffixes.append(trailing)
    for index, suffix in enumerate(suffixes):
        if suffix and (index + 1 >= len(payloads) or
                       not payloads[index + 1].startswith(suffix)):
            raise ValueError(f"{label} over-read suffix was not preserved in the next line")
    return values


def _prefix_completion_shares_chunk(chunks: list[dict[str, Any]], prefix: bytes
                                    ) -> tuple[bool, bool]:
    seen = bytearray()
    starts_in_prior_chunk = False
    completion_with_remainder = False
    for chunk in chunks:
        payload = bytes.fromhex(chunk["data_hex"])
        prior_length = len(seen)
        combined = bytes(seen) + payload
        start = combined.find(prefix)
        if start >= 0:
            end = start + len(prefix)
            if start < prior_length and end > prior_length:
                starts_in_prior_chunk = True
            if end > prior_length and len(combined) > end:
                completion_with_remainder = True
        seen.extend(payload)
    return starts_in_prior_chunk, completion_with_remainder


def _post_prefix_serial_timing(chunks: list[dict[str, Any]], prefix: bytes
                               ) -> dict[str, Any]:
    """Recompute primary analyzer post-prefix read brackets from exact chunks."""
    seen = bytearray()
    prefix_observed = False
    shared_with_remainder = False
    post_prefix_waits: list[int] = []
    post_prefix_nonempty_waits: list[int] = []
    for chunk in chunks:
        payload = bytes.fromhex(chunk["data_hex"])
        if chunk.get("read_source") == "serial":
            if bytes(seen).find(prefix) >= 0:
                wait_ns = chunk["complete_monotonic_ns"] - chunk["start_monotonic_ns"]
                post_prefix_waits.append(wait_ns)
                if payload:
                    post_prefix_nonempty_waits.append(wait_ns)
            else:
                combined = bytes(seen) + payload
                start = combined.find(prefix)
                if start >= 0:
                    prefix_observed = True
                    end = start + len(prefix)
                    shared_with_remainder = end <= len(combined) and len(combined) > end
        seen.extend(payload)
    return {
        "prefix_observed": prefix_observed or bytes(seen).find(prefix) >= 0,
        "shared_with_remainder": shared_with_remainder,
        "first_post_prefix_serial_read_wait_ns": (
            post_prefix_waits[0] if post_prefix_waits else None),
        "first_post_prefix_nonempty_serial_read_wait_ns": (
            post_prefix_nonempty_waits[0] if post_prefix_nonempty_waits else None),
    }


def _assert_safe_info(value: Any, *, version: str) -> None:
    if (not isinstance(value, dict) or value.get("type") != "info" or
            value.get("firmware") != "sdr8266-tx-fixed-2412" or
            value.get("version") != version or value.get("chip") != "ESP8266EX" or
            value.get("protocol") != 1 or value.get("cpu_mhz") != 80 or
            value.get("flash_bytes") != 4_194_304 or value.get("radio") != "off" or
            value.get("channel") != 0 or value.get("center_mhz") != 0 or
            value.get("tx_pll_offset_units") != 0 or value.get("tx_window_ms") != 0 or
            value.get("tx_clock_readback") is not False or
            value.get("tx_clock_readback_available") is not False or
            any(value.get(key) is not True for key in (
                "shutdown_checks_passed", "tone_gate_off_readback", "pbus_teardown_ok",
                "manual_mode_off_readback", "wifi_off_readback", "tx_clock_disable_issued"))):
        raise ValueError(f"TX {version} INFO does not identify a centered/off ESP8266")


def _empty_queue_check(value: Any, *, before_ns: int | None = None) -> bool:
    if not isinstance(value, dict):
        return False
    counts = [value.get(key) for key in (
        "pushback_bytes", "serial_driver_bytes_waiting", "total_observed_bytes_waiting")]
    observed = value.get("observed_monotonic_ns")
    return (
        all(isinstance(item, int) and not isinstance(item, bool) and item == 0
            for item in counts) and
        counts[0] + counts[1] == counts[2] and
        value.get("scope") == (
            "instantaneous host queue check; bytes arriving afterward are not covered") and
        isinstance(observed, int) and not isinstance(observed, bool) and
        (before_ns is None or observed <= before_ns))


def verify(plan_path: Path, run_path: Path) -> dict[str, Any]:
    """Return a standard-library verification receipt for the frozen run."""
    plan_path = plan_path.resolve()
    run_path = run_path.resolve()
    plan = _json(plan_path)
    run = _json(run_path)
    plan_rel = plan_path.relative_to(ROOT.resolve()).as_posix()
    run_rel = run_path.relative_to(ROOT.resolve()).as_posix()
    plan_hash = _sha256(plan_path)
    outputs = plan.get("outputs", {})
    if (outputs.get("preregistration") != plan_rel or outputs.get("run") != run_rel or
            run.get("preregistration_file") != plan_rel or
            run.get("preregistration_sha256") != plan_hash or
            run.get("schema") != "sdr8266-raw32-tx-arm-probe-run/1"):
        raise ValueError("run is not bound to this exact frozen plan and output path")
    if run.get("result") != "PASS":
        raise ValueError("primary run receipt is not PASS")

    protocol = run.get("protocol")
    if not isinstance(protocol, dict):
        raise ValueError("run protocol receipt is missing")
    writes = protocol.get("command_writes")
    expected_sequence = [INFO, ARM, ESTOP, INFO]
    if not isinstance(writes, list) or len(writes) != len(expected_sequence):
        raise ValueError("command ledger does not contain the one-event sequence")
    observed_sequence: list[bytes] = []
    previous_write_completion: int | None = None
    arm_entry: dict[str, Any] | None = None
    for index, (entry, expected) in enumerate(zip(writes, expected_sequence, strict=True)):
        if not isinstance(entry, dict):
            raise ValueError("command ledger has a malformed entry")
        try:
            command = bytes.fromhex(entry.get("command_hex", ""))
        except (TypeError, ValueError) as exc:
            raise ValueError("command ledger contains invalid command bytes") from exc
        if (command != expected or entry.get("command_ascii") != expected.decode("ascii") or
                entry.get("bytes_requested") != len(expected) or
                entry.get("bytes_written") != len(expected) or
                entry.get("write_result") != "PASS"):
            raise ValueError("command ledger bytes or full-write receipt do not match")
        start = entry.get("write_start_monotonic_ns")
        completion = entry.get("write_complete_monotonic_ns")
        if (not isinstance(start, int) or isinstance(start, bool) or
                not isinstance(completion, int) or isinstance(completion, bool) or
                start > completion or
                (previous_write_completion is not None and start < previous_write_completion)):
            raise ValueError("command write timestamps are invalid or out of order")
        previous_write_completion = completion
        observed_sequence.append(command)
        if index == 1:
            arm_entry = entry

    command_hex_ascii = [str(item.get("command_ascii", "")) for item in writes]
    command_hex = [bytes.fromhex(item["command_hex"]) for item in writes]
    if (observed_sequence != expected_sequence or
            run.get("arm_command_count") != 1 or protocol.get("arm_command_count") != 1 or
            protocol.get("arm_command_intent_count") != 1 or
            run.get("start_command_count") != 0 or protocol.get("start_command_count") != 0 or
            run.get("start_command_sent") is not False or
            run.get("commanded_rf_burst") is not False or
            protocol.get("no_tx_start_gate") is not True or
            any(text.startswith("TX START") for text in command_hex_ascii) or
            any(command.startswith(START_PREFIX) for command in command_hex) or
            protocol.get("normal_estop_command_count") != 1):
        raise ValueError("ARM/START counts or exact command sequence are invalid")
    assert arm_entry is not None
    embedded_guard = arm_entry.get("pre_write_guard")
    protocol_guard = protocol.get("pre_arm_buffer_state_immediately_before_write")
    arm_start = arm_entry["write_start_monotonic_ns"]
    if (arm_entry.get("pre_write_guard_passed") is not True or
            not isinstance(embedded_guard, dict) or embedded_guard != protocol_guard or
            not _empty_queue_check(embedded_guard, before_ns=arm_start)):
        raise ValueError("ARM write is not bound to a preceding empty serial-queue check")

    arm_raw, arm_trailing, arm_chunks = capture_bytes(
        protocol.get("arm_capture"), label="ARM response")
    if (arm_trailing or not arm_raw.endswith(b"\r\n") or
            protocol["arm_capture"].get("terminator") != "CRLF" or
            protocol["arm_capture"].get("completion_reason") != "terminator" or
            protocol["arm_capture"].get("empty_read_observed") is not False):
        raise ValueError("ARM response is not a complete exact CRLF line")
    arm_fields = parse_fields(arm_raw, ARM_PREFIX)
    if any(arm_fields.get(key) != value for key, value in ARM_FIELDS.items()):
        raise ValueError("ARM response does not match the fixed TX 0.1.24 profile")

    pre_info = protocol.get("pre_arm_info", {})
    pre_info_rows = pre_info.get("lines") if isinstance(pre_info, dict) else None
    if pre_info.get("result") != "PASS" or not isinstance(pre_info_rows, list):
        raise ValueError("pre-ARM INFO response set is incomplete")
    pre_json = _json_response_lines(pre_info_rows, label="pre-ARM INFO")
    safe_pre = [row for row in pre_json if row.get("type") == "info"]
    if len(safe_pre) != 1:
        raise ValueError("pre-ARM response did not contain exactly one INFO object")
    _assert_safe_info(safe_pre[0], version="0.1.24")
    if not _empty_queue_check(protocol.get("pre_arm_buffer_state_after_info")):
        raise ValueError("pre-ARM INFO left observed bytes queued")

    stop_raw, stop_trailing, _stop_chunks = capture_bytes(
        protocol.get("stop_capture"), label="ESTOP response")
    if (stop_trailing or protocol.get("stop_result") != "PASS" or
            protocol.get("post_stop_safe_off") is not True):
        raise ValueError("normal ESTOP or live safe-off gate did not pass")
    if (not stop_raw.endswith(b"\n") or
            protocol["stop_capture"].get("terminator") != "LF" or
            protocol["stop_capture"].get("completion_reason") != "terminator"):
        raise ValueError("ESTOP response is not a complete LF-terminated line")
    stop_fields = parse_fields(stop_raw, STOP_PREFIX)
    if any(stop_fields.get(key) != value for key, value in STOP_FIELDS.items()):
        raise ValueError("ESTOP response is missing a required safe-off field")
    post_info = protocol.get("post_stop_info", {})
    post_rows = post_info.get("lines") if isinstance(post_info, dict) else None
    if post_info.get("result") != "PASS" or not isinstance(post_rows, list):
        raise ValueError("post-stop INFO response set is incomplete")
    post_json = _json_response_lines(post_rows, label="post-stop INFO")
    safe_post = [row for row in post_json if row.get("type") == "info"]
    if len(safe_post) != 1:
        raise ValueError("post-stop response did not contain exactly one INFO object")
    _assert_safe_info(safe_post[0], version="0.1.24")

    installation_path = _repo_path(outputs.get("installation"), "installation receipt")
    restoration_path = _repo_path(outputs.get("restoration"), "restoration receipt")
    installation = _json(installation_path)
    restoration = _json(restoration_path)
    target_artifact = plan.get("artifacts", {}).get("source_target", {})
    installed = installation.get("boards", {}).get("B", {}).get("flash", {})
    installed_readback = installed.get("readback", {})
    if (installation.get("result") != "PASS" or
            installed.get("readback_sha256_check") != "PASS" or
            installed.get("image_sha256") != target_artifact.get("image_sha256") or
            installed_readback.get("readback_sha256") != target_artifact.get("image_sha256") or
            installed_readback.get("readback_bytes") != target_artifact.get("image_bytes")):
        raise ValueError("TX 0.1.24 installation readback does not match the frozen image")

    restore_b = restoration.get("restored_B", {})
    restored_image = restore_b.get("image", {})
    restore_artifact = plan.get("artifacts", {}).get("restore_B", {})
    restored_readback = restored_image.get("readback", {})
    if (restoration.get("result") != "PASS" or
            restoration.get("target_safe_off_before_restore", {}).get("result") != "PASS" or
            restore_b.get("result") != "PASS" or
            restored_image.get("readback_sha256_check") != "PASS" or
            restored_image.get("image_sha256") != restore_artifact.get("image_sha256") or
            restored_readback.get("readback_sha256") != restore_artifact.get("image_sha256") or
            restored_readback.get("readback_bytes") != restore_artifact.get("image_bytes")):
        raise ValueError("exact TX 0.1.18 restore image readback did not pass")
    postflight = restoration.get("postflight", {})
    collection_path = _repo_path(postflight.get("collection_file"), "postflight collection")
    collection = _json(collection_path)
    if (postflight.get("result") != "PASS" or postflight.get("identity_match") is not True or
            postflight.get("profiles_passed") is not True or
            postflight.get("all_devices_radio_off_verified") is not True or
            _sha256(collection_path) != postflight.get("collection_sha256") or
            collection.get("result") != "PASS" or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("preflight_profiles_passed") is not True):
        raise ValueError("fresh all-board postflight did not pass")
    for alias in "ABC":
        identity = str(plan.get("boards", {}).get(alias, {}).get(
            "usb_identity_sha256", "")).upper()
        port = plan.get("boards", {}).get(alias, {}).get("port_at_preflight")
        if (str(collection.get("usb_identity_sha256_by_alias", {}).get(alias, "")).upper() != identity or
                collection.get("selected_ports", {}).get(alias) != port):
            raise ValueError(f"Board {alias} postflight identity differs from the frozen plan")
        receipt_name = collection.get("receipts", {}).get(alias)
        if not isinstance(receipt_name, str) or Path(receipt_name).name != receipt_name:
            raise ValueError(f"Board {alias} postflight receipt path is invalid")
        board = _json(collection_path.parent / receipt_name)
        info = board.get("firmware", {})
        restore_profile = plan["boards"][alias]["restore_profile"]
        if (board.get("result") != "PASS" or info.get("chip") != "ESP8266EX" or
                info.get("radio") != "off" or
                info.get("firmware") != restore_profile.get("firmware") or
                info.get("version") != restore_profile.get("version") or
                info.get("cpu_mhz") != restore_profile.get("cpu_mhz")):
            raise ValueError(f"Board {alias} postflight profile/radio state is invalid")
        if alias in "AC" and board.get("radio_off_verified_at_collection_end") is not True:
            raise ValueError(f"Board {alias} lacks its collection-end radio-off check")
        if alias == "B" and (board.get("radio_off_verified") is not True or
                              board.get("shutdown_checks_passed") is not True):
            raise ValueError("Board B lacks its postflight shutdown checks")

    analysis_path = _repo_path(outputs.get("analysis"), "primary analysis")
    analysis = _json(analysis_path)
    gates = analysis.get("gates", {})
    if (analysis.get("result") != "PASS" or
            analysis.get("diagnostic_outcome") != "COMPLETE_EXPECTED_ACK" or
            not isinstance(gates, dict) or not gates or
            any(value != "PASS" for value in gates.values())):
        raise ValueError("primary analysis does not report every procedure gate PASS")

    arm_write_complete = arm_entry["write_complete_monotonic_ns"]
    first_nonempty = next((chunk for chunk in arm_chunks
                           if bytes.fromhex(chunk["data_hex"])), None)
    if first_nonempty is None:
        raise ValueError("ARM response has no nonempty serial read")
    first_read_wait_ns = (first_nonempty["complete_monotonic_ns"] -
                          first_nonempty["start_monotonic_ns"])
    first_read_start_after_arm_ns = (
        first_nonempty["start_monotonic_ns"] - arm_write_complete)
    first_chunk_elapsed_ns = (first_nonempty["complete_monotonic_ns"] -
                              arm_write_complete)
    prior_timeout_ns = int(float(plan["procedure"]["prior_host_read_timeout_s"]) *
                           1_000_000_000)
    historical_prefix = bytes.fromhex(
        plan["procedure"]["historical_partial_arm_prefix_hex"])
    prefix_starts_in_prior_chunk, prefix_completion_with_remainder = (
        _prefix_completion_shares_chunk(arm_chunks, historical_prefix))
    primary_timing = analysis.get("arm_response_timing", {})
    prefix_timing = _post_prefix_serial_timing(arm_chunks, historical_prefix)
    primary_elapsed_flag = primary_timing.get(
        "first_chunk_completion_elapsed_exceeds_prior_read_timeout")
    primary_post_prefix_exceeded = primary_timing.get(
        "read_wait_after_historical_partial_prefix_exceeds_prior_timeout")
    expected_post_prefix_exceeded = (
        not prefix_timing["shared_with_remainder"] and
        prefix_timing["first_post_prefix_nonempty_serial_read_wait_ns"] is not None and
        prefix_timing["first_post_prefix_nonempty_serial_read_wait_ns"] > prior_timeout_ns)
    primary_timing_consistent = (
        primary_timing.get("first_nonempty_chunk_read_completion_after_arm_write_ns") ==
        first_chunk_elapsed_ns and
        primary_timing.get("first_nonempty_chunk_read_source") ==
        first_nonempty["read_source"] and
        primary_timing.get("historical_prefix_observed") == prefix_timing["prefix_observed"] and
        primary_timing.get("historical_prefix_and_remainder_shared_serial_chunk") ==
        prefix_timing["shared_with_remainder"] and
        primary_timing.get("first_post_prefix_serial_read_wait_ns") ==
        prefix_timing["first_post_prefix_serial_read_wait_ns"] and
        primary_timing.get("first_post_prefix_nonempty_serial_read_wait_ns") ==
        prefix_timing["first_post_prefix_nonempty_serial_read_wait_ns"] and
        primary_elapsed_flag == (first_chunk_elapsed_ns > prior_timeout_ns) and
        primary_post_prefix_exceeded == expected_post_prefix_exceeded)
    if not primary_timing_consistent:
        raise ValueError("primary ARM timing fields disagree with independent raw-chunk replay")
    return {
        "schema": "sdr8266-raw32-tx-arm-probe-independent-verification/3",
        "claim_class": "NATIVE-EXECUTED / PHYSICAL-TRANSPORT-REPLAY",
        "result": "PASS",
        "scientific_disposition": "ONE_EVENT_DIAGNOSTIC; NO RELIABILITY ESTIMATE",
        "diagnostic_outcome": "COMPLETE_EXPECTED_ACK",
        "binding": {
            "plan_file": plan_rel,
            "plan_sha256": plan_hash,
            "run_file": run_rel,
            "run_sha256": _sha256(run_path),
            "verifier_file": Path(__file__).resolve().relative_to(
                ROOT.resolve()).as_posix(),
            "verifier_sha256": _sha256(Path(__file__).resolve()),
            "analysis_file": analysis_path.relative_to(ROOT.resolve()).as_posix(),
            "analysis_sha256": _sha256(analysis_path),
            "installation_sha256": _sha256(installation_path),
            "restoration_sha256": _sha256(restoration_path),
            "postflight_collection_sha256": _sha256(collection_path),
        },
        "supersedes": {
            "file": "evidence/physical/raw32-tx-arm-probe/run-20261202T045030Z/independent-verification-v2.json",
            "reason": (
                "Version 3 adds independent agreement checks for the primary timing fields and "
                "validates every off/readback field and queue-guard scope. Frozen physical "
                "evidence is unchanged."),
        },
        "gates": {
            "exact_plan_and_run_binding": "PASS",
            "raw_arm_chunks_reconstruct_ack": "PASS",
            "expected_fixed_profile_fields": "PASS",
            "one_arm_zero_start_exact_command_sequence": "PASS",
            "estop_and_live_safe_off": "PASS",
            "tx_0_1_24_installation_readback": "PASS",
            "exact_tx_0_1_18_restore_readback": "PASS",
            "fresh_a_b_c_identity_and_radio_off_postflight": "PASS",
            "primary_independent_analysis": "PASS",
            "primary_arm_timing_matches_raw_chunk_replay": "PASS",
        },
        "arm_response": {
            "raw_bytes_length": len(arm_raw),
            "terminator": "CRLF",
            "fields": arm_fields,
            "expected_fields": ARM_FIELDS,
            "chunks": [
                {"requested_bytes": chunk["requested_bytes"],
                 "observed_bytes": len(bytes.fromhex(chunk["data_hex"])),
                 "read_source": chunk["read_source"]}
                for chunk in arm_chunks
            ],
        },
        "commands": {
            "sequence": [command.decode("ascii").replace("\n", "+ LF")
                         for command in observed_sequence],
            "arm_count": run["arm_command_count"],
            "start_count": run["start_command_count"],
            "commanded_rf_burst": run["commanded_rf_burst"],
        },
        "host_timing_context": {
            "first_nonempty_read_call_wait_ns": first_read_wait_ns,
            "time_from_arm_write_complete_to_first_read_start_ns":
                first_read_start_after_arm_ns,
            "first_nonempty_read_completion_after_arm_write_ns": first_chunk_elapsed_ns,
            "prior_per_read_timeout_ns": prior_timeout_ns,
            "first_read_call_exceeded_prior_per_read_timeout":
                first_read_wait_ns > prior_timeout_ns,
            "first_chunk_total_elapsed_exceeded_prior_timeout":
                first_chunk_elapsed_ns > prior_timeout_ns,
            "primary_analysis_elapsed_flag": primary_elapsed_flag,
            "primary_elapsed_flag_scope_note": (
                "The primary field compares total time since ARM write completion with a "
                "per-read timeout. It includes time before the read call began; the actual "
                "first read-call duration is reported separately above."),
            "historical_prefix_started_in_prior_chunk": prefix_starts_in_prior_chunk,
            "historical_prefix_completion_and_remainder_shared_one_chunk":
                prefix_completion_with_remainder,
            "first_post_prefix_serial_read_wait_ns":
                prefix_timing["first_post_prefix_serial_read_wait_ns"],
            "first_post_prefix_nonempty_serial_read_wait_ns":
                prefix_timing["first_post_prefix_nonempty_serial_read_wait_ns"],
            "primary_post_prefix_timeout_flag": primary_post_prefix_exceeded,
            "inter_byte_wait_after_historical_prefix_measured": False,
            "timing_claim": "host serial call brackets only; no per-byte arrival or RF timing",
        },
        "limits": [
            "The prior malformed acknowledgment had no retained raw UART bytes, so this run cannot prove its cause.",
            "One complete response is not a reliability estimate.",
            "ARM gate-off readback is not a verified zero-RF measurement.",
            "No RF output, spectrum, carrier, or sample-clock calibration was performed.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    plan_path = args.plan if args.plan.is_absolute() else ROOT / args.plan
    run_path = args.run if args.run.is_absolute() else ROOT / args.run
    output = args.output if args.output.is_absolute() else ROOT / args.output
    receipt = verify(plan_path, run_path)
    if not output.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("verification output must remain inside the repository")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "result": receipt["result"],
        "diagnostic_outcome": receipt["diagnostic_outcome"],
        "arm_bytes": receipt["arm_response"]["raw_bytes_length"],
        "arm_count": receipt["commands"]["arm_count"],
        "start_count": receipt["commands"]["start_count"],
        "output": output.relative_to(ROOT.resolve()).as_posix(),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
