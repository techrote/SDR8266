#!/usr/bin/env python3
"""Independently verify one saved RAW32 bank-smoke run using the stdlib only.

This verifier deliberately does not import the capture parser or physical
runner. It reads only the preregistration, installation, run, restoration,
capture sidecar, metadata bytes, and RAW32 payload from the selected run
directory. The resulting receipt is separate from those immutable inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import struct
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


VERIFY_SCHEMA = "sdr8266-raw32-bank-smoke-independent-verification/1"
PLAN_SCHEMA = "sdr8266-raw32-bank-smoke-preregistration/1"
INSTALL_SCHEMA = "sdr8266-raw32-bank-smoke-installation/1"
RUN_SCHEMA = "sdr8266-raw32-bank-smoke-run/1"
RESTORE_SCHEMA = "sdr8266-raw32-bank-smoke-restoration/1"
CAPTURE_SCHEMA = "sdr8266-raw32-bank-capture/1"

ROWS = 32
SAMPLES_PER_ROW = 64
FIRST_US = 1_000
PERIOD_US = 2_200
MAX_LATENESS_US = 1_000
PREFILL = "5AA"
PREFILL_WORDS = 2_048
METADATA_BYTES = ROWS * 16
PAYLOAD_BYTES = ROWS * SAMPLES_PER_ROW * 4
ROW_STATUS_OK = ((SAMPLES_PER_ROW + 1) << 16) | SAMPLES_PER_ROW
ROW_RECORD = struct.Struct("<IIII")
U32_MASK = 0xFFFFFFFF
HEX8 = re.compile(r"[0-9A-Fa-f]{8}\Z")


class VerificationFailure(Exception):
    """A concrete integrity or receipt-binding failure."""

    def __init__(self, gate: str, detail: str, checks: list[str]):
        super().__init__(detail)
        self.gate = gate
        self.detail = detail
        self.checks = list(checks)


class _Audit:
    def __init__(self) -> None:
        self.passed: list[str] = []

    def require(self, gate: str, condition: bool, detail: str) -> None:
        if not condition:
            raise VerificationFailure(gate, detail, self.passed)
        self.passed.append(gate)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise VerificationFailure("inputs", f"cannot read {label} ({type(exc).__name__})", []) from exc
    except json.JSONDecodeError as exc:
        raise VerificationFailure("inputs", f"{label} is malformed JSON at byte {exc.pos}", []) from exc
    if not isinstance(value, dict):
        raise VerificationFailure("inputs", f"{label} must be a JSON object", [])
    return value


def _read_bytes(path: Path, label: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise VerificationFailure("inputs", f"cannot read {label} ({type(exc).__name__})", []) from exc


def _crc32(data: bytes) -> str:
    return f"{zlib.crc32(data) & U32_MASK:08X}"


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9A-Fa-f]{64}", value) is not None


def _parse_wire_line(line: Any, prefix: str, label: str,
                     audit: _Audit) -> dict[str, str]:
    audit.require(f"{label}_prefix", isinstance(line, str) and line.startswith(prefix),
                  f"{label} wire line has the wrong prefix")
    fields: dict[str, str] = {}
    for token in line[len(prefix):].strip().split():
        if "=" not in token:
            raise VerificationFailure(f"{label}_fields", f"{label} has a malformed field", audit.passed)
        key, value = token.split("=", 1)
        if not key or not value or key in fields:
            raise VerificationFailure(f"{label}_fields", f"{label} has an empty or duplicate field", audit.passed)
        fields[key] = value
    return fields


def _wire_numbers(fields: dict[str, str], expected: set[str], hex_fields: set[str],
                  label: str, audit: _Audit,
                  text_fields: set[str] | None = None) -> dict[str, int | str]:
    audit.require(f"{label}_field_set", set(fields) == expected,
                  f"{label} fields differ from the fixed protocol")
    text_fields = text_fields or set()
    result: dict[str, int | str] = {}
    for key, value in fields.items():
        if key in text_fields:
            result[key] = value
        elif key in hex_fields:
            if HEX8.fullmatch(value) is None:
                raise VerificationFailure(f"{label}_field_values",
                                          f"{label} {key} is not eight-digit hexadecimal",
                                          audit.passed)
            result[key] = int(value, 16)
        else:
            if not value.isdecimal():
                raise VerificationFailure(f"{label}_field_values",
                                          f"{label} {key} is not an unsigned decimal integer",
                                          audit.passed)
            result[key] = int(value, 10)
        if key not in text_fields and not 0 <= result[key] <= U32_MASK:
            raise VerificationFailure(f"{label}_field_values",
                                      f"{label} {key} exceeds uint32", audit.passed)
    audit.passed.append(f"{label}_field_values")
    return result


def _parse_metadata(metadata: bytes, first_us: int, period_us: int,
                    max_lateness_us: int, audit: _Audit) -> tuple[list[dict[str, int]], int]:
    audit.require("metadata_length", len(metadata) == METADATA_BYTES,
                  f"metadata length is {len(metadata)}, expected {METADATA_BYTES}")
    parsed: list[dict[str, int]] = []
    previous_start: int | None = None
    max_lateness = 0
    for row_index in range(ROWS):
        start, elapsed_cycles, status, changed = ROW_RECORD.unpack_from(
            metadata, row_index * ROW_RECORD.size)
        expected = first_us + row_index * period_us
        lateness = start - expected
        if elapsed_cycles == 0:
            raise VerificationFailure("metadata_rows", f"row {row_index} has zero elapsed cycles", audit.passed)
        if status != ROW_STATUS_OK:
            raise VerificationFailure("metadata_rows",
                                      f"row {row_index} status word differs from the 64-sample success word",
                                      audit.passed)
        if changed != SAMPLES_PER_ROW:
            raise VerificationFailure("metadata_rows", f"row {row_index} changed count is not 64", audit.passed)
        if lateness < 0:
            raise VerificationFailure("metadata_rows",
                                      f"row {row_index} starts before its CPU-local schedule", audit.passed)
        if lateness > max_lateness_us:
            raise VerificationFailure("metadata_rows",
                                      f"row {row_index} exceeds the fixed CPU-schedule lateness bound",
                                      audit.passed)
        if previous_start is not None and start <= previous_start:
            raise VerificationFailure("metadata_rows", f"row {row_index} start is not strictly increasing",
                                      audit.passed)
        parsed.append({
            "row": row_index,
            "start_us": start,
            "expected_start_us": expected,
            "lateness_us": lateness,
            "elapsed_cycles": elapsed_cycles,
            "status_word": status,
            "changed": changed,
        })
        max_lateness = max(max_lateness, lateness)
        previous_start = start
    audit.passed.append("metadata_rows")
    return parsed, max_lateness


def _sequence(first_seq: int, row_index: int) -> int:
    value = (first_seq + row_index) & U32_MASK
    return value or 1


def _prefill_marker(sequence: int, sample_index: int) -> int:
    return ((int(PREFILL, 16) << 20) |
            (0x00050000 ^ ((sequence & 0xFFF) << 4))) ^ sample_index


def _validate_payload_markers(payload: bytes, first_seq: int, audit: _Audit) -> int:
    audit.require("payload_length", len(payload) == PAYLOAD_BYTES,
                  f"payload length is {len(payload)}, expected {PAYLOAD_BYTES}")
    changed_words = 0
    for row_index in range(ROWS):
        sequence = _sequence(first_seq, row_index)
        row_start = row_index * SAMPLES_PER_ROW * 4
        for sample_index in range(SAMPLES_PER_ROW):
            word = struct.unpack_from("<I", payload, row_start + sample_index * 4)[0]
            if word != _prefill_marker(sequence, sample_index):
                changed_words += 1
    audit.require("prefill_marker_changes", changed_words == ROWS * SAMPLES_PER_ROW,
                  "one or more captured words still equal their row prefill marker")
    return changed_words


def _check_all_off(value: Any) -> bool:
    if not isinstance(value, dict) or value.get("all_off") is not True:
        return False
    boards = value
    for alias in "ABC":
        entry = boards.get(alias)
        if not isinstance(entry, dict) or entry.get("result") != "PASS" or entry.get("radio_off_verified") is not True:
            return False
        firmware = entry.get("firmware")
        if not isinstance(firmware, dict):
            firmware = entry.get("status", {}).get("firmware")
        if not isinstance(firmware, dict) or firmware.get("radio") != "off":
            return False
    return True


def _verify(run_dir: Path, audit: _Audit) -> dict[str, Any]:
    plan_path = run_dir / "preregistration.json"
    installation_path = run_dir / "installation.json"
    run_path = run_dir / "run.json"
    restoration_path = run_dir / "restoration.json"
    capture_path = run_dir / "capture" / "bank.bank.json"
    metadata_path = run_dir / "capture" / "bank.metadata.bin"
    payload_path = run_dir / "capture" / "bank.raw32"

    plan = _read_json(plan_path, "preregistration.json")
    installation = _read_json(installation_path, "installation.json")
    run = _read_json(run_path, "run.json")
    restoration = _read_json(restoration_path, "restoration.json")
    capture = _read_json(capture_path, "capture/bank.bank.json")
    metadata = _read_bytes(metadata_path, "capture/bank.metadata.bin")
    payload = _read_bytes(payload_path, "capture/bank.raw32")

    audit.require("receipt_schemas",
                  plan.get("schema") == PLAN_SCHEMA and
                  installation.get("schema") == INSTALL_SCHEMA and
                  run.get("schema") == RUN_SCHEMA and
                  restoration.get("schema") == RESTORE_SCHEMA and
                  capture.get("schema") == CAPTURE_SCHEMA,
                  "one or more saved receipts use an unexpected schema")
    audit.require("frozen_plan_unchanged", plan.get("result") == "NOT-RUN",
                  "preregistration result is not the immutable NOT-RUN state")
    scope = plan.get("scope", {})
    fixed = plan.get("fixed_bank_profile", {})
    audit.require("source_off_scope",
                  scope.get("capture_count") == 1 and
                  scope.get("source_alias") is None and
                  scope.get("source_commands_during_capture") is False and
                  scope.get("custom_transmission") is False and
                  fixed.get("source_off") is True,
                  "plan is not the single source-off, no-transmit bank smoke")
    audit.require("fixed_plan_geometry",
                  fixed.get("rows") == ROWS and
                  fixed.get("samples_per_row") == SAMPLES_PER_ROW and
                  fixed.get("first_us") == FIRST_US and
                  fixed.get("period_us") == PERIOD_US and
                  fixed.get("max_row_lateness_us") == MAX_LATENESS_US and
                  fixed.get("prefill") == PREFILL,
                  "plan differs from the fixed 32x64 bank profile")

    plan_hash = _sha256(plan_path.read_bytes())
    plan_refs = [installation.get("preregistration_sha256"),
                 run.get("preregistration_sha256"),
                 restoration.get("preregistration_sha256")]
    plan_files = [installation.get("preregistration_file"), run.get("preregistration_file"),
                  restoration.get("preregistration_file")]
    audit.require("plan_run_binding",
                  all(value == plan_hash for value in plan_refs) and
                  len(set(plan_files)) == 1 and
                  str(plan_files[0]).replace("\\", "/").endswith("preregistration.json"),
                  "installation, run, or restoration is not bound to the frozen plan")

    outputs = plan.get("outputs", {})
    installation_ref = outputs.get("installation_checkpoint")
    payload_ref = outputs.get("capture_payload")
    audit.require("planned_output_binding",
                  isinstance(installation_ref, str) and installation_ref.endswith("installation.json") and
                  isinstance(payload_ref, str) and payload_ref.endswith("capture/bank.raw32") and
                  run.get("installation_checkpoint_file") == installation_ref and
                  run.get("capture_file") == payload_ref and
                  restoration.get("installation_checkpoint_file") == installation_ref,
                  "run outputs do not match the frozen plan paths")
    installation_hash = _sha256(installation_path.read_bytes())
    audit.require("installation_checkpoint_binding",
                  restoration.get("installation_checkpoint_sha256") == installation_hash,
                  "restoration does not bind the exact installation checkpoint")

    audit.require("primary_results_pass",
                  installation.get("result") == "PASS" and
                  run.get("result") == "PASS" and run.get("phase") == "COMPLETE" and
                  run.get("failure") is None and capture.get("result") == "PASS" and
                  restoration.get("result") == "PASS" and restoration.get("phase") == "COMPLETE",
                  "one or more primary acquisition/installation/restoration gates did not pass")
    audit.require("target_flash_attempted",
                  installation.get("target_flash_attempted") is True and
                  run.get("target_flash_attempted") is True and
                  restoration.get("target_flash_attempted") is True,
                  "receipts do not consistently record the target flash attempt")

    artifacts = plan.get("artifacts", {})
    bank_image = artifacts.get("bank_target", {})
    target_flash = installation.get("target_flash", {})
    target_readback = target_flash.get("readback", {})
    bank_hash = bank_image.get("image_sha256")
    bank_bytes = bank_image.get("image_bytes")
    audit.require("target_image_readback",
                  _is_sha256(bank_hash) and type(bank_bytes) is int and
                  target_flash.get("image_sha256") == bank_hash and
                  target_flash.get("image_bytes") == bank_bytes and
                  target_flash.get("write_verify") == "PASS" and
                  target_flash.get("readback_sha256_check") == "PASS" and
                  target_readback.get("readback_bytes") == bank_bytes and
                  target_readback.get("readback_sha256") == bank_hash,
                  "installed BANK32 image does not match the frozen image hash/length")

    restore_plan = artifacts.get("restore_C", {})
    restore_flash = restoration.get("restore_flash", {})
    restore_readback = restore_flash.get("readback", {})
    restore_hash = restore_plan.get("image_sha256")
    restore_bytes = restore_plan.get("image_bytes")
    prior_readback = installation.get("board_c_prior_image_readback", {})
    audit.require("board_c_exact_app_restore",
                  _is_sha256(restore_hash) and type(restore_bytes) is int and
                  prior_readback.get("readback_bytes") == restore_bytes and
                  prior_readback.get("readback_sha256") == restore_hash and
                  restore_flash.get("image_bytes") == restore_bytes and
                  restore_flash.get("image_sha256") == restore_hash and
                  restore_flash.get("write_verify") == "PASS" and
                  restore_flash.get("readback_sha256_check") == "PASS" and
                  restore_readback.get("readback_bytes") == restore_bytes and
                  restore_readback.get("readback_sha256") == restore_hash and
                  restoration.get("restored_profile_verified") is True,
                  "Board C app image was not exactly restored/read back")

    safe_off = restoration.get("all_board_safe_off")
    run_safe_off = run.get("final_all_board_safe_off")
    audit.require("all_board_safe_off",
                  restoration.get("all_devices_radio_off_verified") is True and
                  _check_all_off(safe_off) and _check_all_off(run_safe_off) and
                  restoration.get("all_board_safe_off") == run_safe_off,
                  "final all-board radio-off verification did not pass consistently")
    nested_restore = run.get("restoration", {})
    audit.require("run_restoration_binding",
                  isinstance(nested_restore, dict) and
                  nested_restore.get("result") == "PASS" and
                  nested_restore.get("installation_checkpoint_sha256") == installation_hash and
                  nested_restore.get("all_devices_radio_off_verified") is True and
                  _check_all_off(nested_restore.get("all_board_safe_off")),
                  "run receipt restoration summary differs from the standalone receipt")

    profile = plan["fixed_bank_profile"]
    ready = capture.get("ready", {})
    start = capture.get("start", {})
    data = capture.get("data", {})
    bank_profile = capture.get("bank_profile", {})
    audit.require("capture_profile_binding",
                  bank_profile == {
                      "first_us": profile["first_us"],
                      "max_row_lateness_us": profile["max_row_lateness_us"],
                      "metadata_bytes": METADATA_BYTES,
                      "payload_bytes": PAYLOAD_BYTES,
                      "period_us": profile["period_us"],
                      "rows": ROWS,
                      "samples_per_row": SAMPLES_PER_ROW,
                  } and
                  ready.get("first_seq") == data.get("first_seq") == start.get("first_seq") and
                  ready.get("rows") == data.get("rows") == start.get("rows") == ROWS and
                  ready.get("samples") == data.get("samples") == start.get("samples") == SAMPLES_PER_ROW and
                  ready.get("prefill") == data.get("prefill") == PREFILL and
                  ready.get("prefill_words") == PREFILL_WORDS and
                  ready.get("prefill_mismatches") == 0 and
                  ready.get("lease_ms") == 1_500 and
                  start.get("first_us") == FIRST_US and start.get("period_us") == PERIOD_US,
                  "BANKREADY/START/DATA/profile summaries do not agree with the frozen bank")

    data_line = _parse_wire_line(capture.get("data_wire_line"), "BANKDATA ", "bankdata", audit)
    data_fields = _wire_numbers(
        data_line,
        {"rows", "samples", "metadata_bytes", "payload_bytes", "metadata_crc32",
         "payload_crc32", "first_seq", "prefill"},
        {"metadata_crc32", "payload_crc32"}, "bankdata", audit, {"prefill"})
    audit.require("bankdata_wire_binding",
                  data_fields["rows"] == ROWS and data_fields["samples"] == SAMPLES_PER_ROW and
                  data_fields["metadata_bytes"] == METADATA_BYTES and
                  data_fields["payload_bytes"] == PAYLOAD_BYTES and
                  data_fields["metadata_crc32"] == int(str(data.get("metadata_crc32", "")), 16) and
                  data_fields["payload_crc32"] == int(str(data.get("payload_crc32", "")), 16) and
                  data_fields["first_seq"] == ready.get("first_seq") and
                  data_fields["prefill"] == PREFILL and data.get("metadata_bytes") == METADATA_BYTES and
                  data.get("payload_bytes") == PAYLOAD_BYTES,
                  "BANKDATA wire header differs from its receipt summary")

    meta_sha, payload_sha = _sha256(metadata), _sha256(payload)
    meta_crc, payload_crc = _crc32(metadata), _crc32(payload)
    capture_result = run.get("capture_result", {})
    audit.require("artifact_hash_crc",
                  len(metadata) == METADATA_BYTES and len(payload) == PAYLOAD_BYTES and
                  meta_sha == capture.get("metadata_sha256") == capture_result.get("metadata_sha256") and
                  payload_sha == capture.get("payload_sha256") == capture_result.get("payload_sha256") and
                  meta_crc == str(capture.get("metadata_crc32_host", "")).upper() and
                  payload_crc == str(capture.get("payload_crc32_host", "")).upper() and
                  meta_crc == str(data.get("metadata_crc32", "")).upper() and
                  payload_crc == str(data.get("payload_crc32", "")).upper(),
                  "metadata/payload byte length, SHA-256, or CRC-32 does not match the receipts")
    audit.require("capture_file_binding",
                  capture_result.get("result") == "PASS" and
                  capture_result.get("radio_off_verified") is True and
                  capture_result.get("files", {}).get("metadata", "").replace("\\", "/").endswith("capture/bank.metadata.bin") and
                  capture_result.get("files", {}).get("payload", "").replace("\\", "/").endswith("capture/bank.raw32") and
                  capture_result.get("files", {}).get("receipt", "").replace("\\", "/").endswith("capture/bank.bank.json"),
                  "capture file references do not bind the fixed run artifacts")

    rows, metadata_max = _parse_metadata(
        metadata, int(profile["first_us"]), int(profile["period_us"]),
        int(profile["max_row_lateness_us"]), audit)
    audit.require("row_receipt_reproduction", capture.get("rows") == rows and
                  capture_result.get("rows") == rows and
                  capture.get("metadata_start_lateness_us_max") == metadata_max,
                  "saved row summary differs from independently decoded metadata")
    changed_words = _validate_payload_markers(payload, int(ready["first_seq"]), audit)

    end_line = _parse_wire_line(capture.get("end_wire_line"), "BANKEND ", "bankend", audit)
    end_fields = _wire_numbers(
        end_line,
        {"rows", "changed", "outside", "guard", "radio_off", "prefill_words",
         "prefill_mismatches", "prefill_crc32", "acquisition_us", "max_lateness_us",
         "missed_deadlines", "lease_ok"},
        {"prefill_crc32"}, "bankend", audit)
    end_summary = capture.get("end", {})
    raw_end_matches = all(end_summary.get(key) == value for key, value in end_fields.items())
    audit.require("bankend_wire_summary_binding", raw_end_matches,
                  "BANKEND wire fields differ from the captured end summary")
    interval_us = [rows[i + 1]["start_us"] - rows[i]["start_us"]
                   for i in range(ROWS - 1)]
    expected_end_gates = (
        end_fields["rows"] == ROWS and
        end_fields["changed"] == ROWS * SAMPLES_PER_ROW and
        end_fields["outside"] == 0 and end_fields["guard"] == 0 and
        end_fields["radio_off"] == 1 and
        end_fields["prefill_words"] == PREFILL_WORDS and
        end_fields["prefill_mismatches"] == 0 and
        end_fields["prefill_crc32"] == int(str(ready.get("prefill_crc32", "")), 16) and
        end_fields["acquisition_us"] > rows[-1]["start_us"] and
        end_fields["acquisition_us"] < 8_000_000 and
        end_fields["missed_deadlines"] == 0 and end_fields["lease_ok"] == 1
    )
    audit.require("bankend_acquisition_gates", expected_end_gates,
                  "BANKEND row/count/guard/prefill/lease gates do not pass")
    firmware_lateness = end_fields["max_lateness_us"]
    audit.require("two_checkpoint_timing_order",
                  firmware_lateness <= MAX_LATENESS_US and
                  firmware_lateness <= metadata_max <= MAX_LATENESS_US and
                  end_summary.get("metadata_start_lateness_us_max") == metadata_max and
                  capture.get("metadata_start_lateness_us_max") == metadata_max and
                  capture.get("schedule_timing", {}).get("firmware_wait_release_max_lateness_us") == firmware_lateness and
                  capture.get("schedule_timing", {}).get("row_metadata_start_max_lateness_us") == metadata_max,
                  "firmware wait-release and later metadata-start lateness ordering/bounds fail")
    audit.require("final_receiver_info_off",
                  capture.get("final_info", {}).get("radio") == "off" and
                  capture.get("radio_off_verified") is True and
                  capture.get("initial_info", {}).get("version") == "BANK32-0.1.0" and
                  capture.get("final_info", {}).get("version") == "BANK32-0.1.0",
                  "final capture INFO does not verify the BANK32 receiver is off")

    audit.require("host_summary_matches_capture",
                  capture_result.get("metadata_sha256") == meta_sha and
                  capture_result.get("payload_sha256") == payload_sha and
                  capture_result.get("end_wire_line") == capture.get("end_wire_line") and
                  capture_result.get("schedule_timing") == capture.get("schedule_timing"),
                  "run-level capture summary differs from the standalone sidecar")

    return {
        "schema": VERIFY_SCHEMA,
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_directory_name": run_dir.name,
        "checks_passed": audit.passed,
        "checks_passed_count": len(audit.passed),
        "plan_sha256": plan_hash,
        "installation_sha256": installation_hash,
        "capture": {
            "rows": ROWS,
            "samples_per_row": SAMPLES_PER_ROW,
            "metadata_bytes": len(metadata),
            "metadata_sha256": meta_sha,
            "metadata_crc32": meta_crc,
            "payload_bytes": len(payload),
            "payload_sha256": payload_sha,
            "payload_crc32": payload_crc,
            "changed_words_vs_prefill_marker": changed_words,
        },
        "cpu_local_schedule": {
            "metadata_start_lateness_us_min": min(row["lateness_us"] for row in rows),
            "metadata_start_lateness_us_max": metadata_max,
            "firmware_wait_release_lateness_us_max": firmware_lateness,
            "inter_row_interval_us_min": min(interval_us),
            "inter_row_interval_us_median": statistics.median(interval_us),
            "inter_row_interval_us_max": max(interval_us),
            "acquisition_us": end_fields["acquisition_us"],
            "scope": "CPU-local micros()/CCOUNT scheduling only; not an RF edge or shared RF/sample clock",
        },
        "restoration": {
            "board_c_exact_app_image_readback": "PASS",
            "all_three_esp8266_radios_off": "PASS",
        },
        "interpretation_limits": [
            "does not calibrate RF frequency, power, timing, or sample rate",
            "does not establish sample semantics or controlled-source association",
            "does not characterize ambient RF",
        ],
    }


def verify_run(run_dir: Path) -> dict[str, Any]:
    audit = _Audit()
    try:
        return _verify(run_dir.resolve(), audit)
    except VerificationFailure as exc:
        return {
            "schema": VERIFY_SCHEMA,
            "result": "FAIL",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "run_directory_name": run_dir.name,
            "checks_passed": exc.checks,
            "checks_passed_count": len(exc.checks),
            "failed_gate": exc.gate,
            "failure": exc.detail,
        }
    except (OSError, ValueError, KeyError, TypeError, struct.error) as exc:
        return {
            "schema": VERIFY_SCHEMA,
            "result": "FAIL",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "run_directory_name": run_dir.name,
            "checks_passed": audit.passed,
            "checks_passed_count": len(audit.passed),
            "failed_gate": "receipt_structure",
            "failure": f"{type(exc).__name__}: malformed or incomplete receipt value",
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True,
                        help="completed run directory containing the frozen plan and receipts")
    args = parser.parse_args()
    receipt = verify_run(args.run_dir)
    output_path = args.run_dir / "independent-verification.json"
    try:
        with output_path.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(receipt, handle, indent=2, sort_keys=True)
            handle.write("\n")
    except FileExistsError:
        parser.error("refusing to overwrite existing independent-verification.json")
    except OSError as exc:
        parser.error(f"cannot write independent verification receipt ({type(exc).__name__})")
    print(json.dumps({
        "result": receipt["result"],
        "verification_receipt": "independent-verification.json",
        "checks_passed_count": receipt.get("checks_passed_count", 0),
        "failed_gate": receipt.get("failed_gate"),
    }, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
