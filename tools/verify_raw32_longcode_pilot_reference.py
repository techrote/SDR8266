#!/usr/bin/env python3
"""Independent standard-library replay for BANK32 long-code pilot evidence.

This verifier deliberately does not import any ``sdr8266`` package or campaign
analyzer code. It decodes the archived wire-format bytes and checks the frozen
score independently so an implementation bug cannot validate itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import statistics
import struct
import sys
import zlib
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sdr8266-raw32-longcode-pilot-reference-replay/1"
PLAN_SCHEMA = "sdr8266-raw32-longcode-pilot-preregistration/1"
RUN_SCHEMA = "sdr8266-raw32-longcode-pilot-run/1"
ANALYSIS_SCHEMA = "sdr8266-raw32-longcode-pilot-campaign-analysis/1"
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
CODE_BITS = "1000110111010100001001011001111"
THRESHOLD = 0.80
ROWS = 32
CODE_ROWS = 31
SAMPLES_PER_ROW = 64
PAYLOAD_BYTES = ROWS * SAMPLES_PER_ROW * 4
METADATA_BYTES = ROWS * 20
FIRST_ROW_US = 1_000
ROW_PERIOD_US = 100_000
MAX_ROW_LATENESS_US = 1_000
MAX_RX_LEASE_US = 8_000_000
READY_LEASE_MS = 1_500
PREFILL = 0x5AA
PREFILL_WORDS = ROWS * SAMPLES_PER_ROW
ROW_STATUS_OK = ((SAMPLES_PER_ROW + 1) << 16) | SAMPLES_PER_ROW
SCORE_TOLERANCE = 1e-12
# The independent statistics call and production fsum implementation differ
# only in floating-point accumulation order; 1e-12 is safely above double
# precision roundoff for 31 bounded q values and far below a threshold-scale gap.
RECEIVERS = ("A", "C")
CONDITIONS = ("source-off", "arm-only", "bounded-active")
BLOCKS = 4


class ReferenceError(ValueError):
    """Raised for malformed or inconsistent campaign evidence."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise ReferenceError(message)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReferenceError(f"duplicate JSON key is ambiguous: {key}")
        result[key] = value
    return result


def _json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReferenceError(f"cannot read {label}: {exc}") from exc
    _need(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256(path.read_bytes())


def _repo_file(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT)
    except ValueError as exc:
        raise ReferenceError(f"{label} must remain inside the SDR8266 repository") from exc
    return resolved


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def _expected_schedule(seed: int) -> list[dict[str, Any]]:
    """Recreate the preregistered block randomization without importing it."""
    _need(isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed < 2**64,
          "schedule seed must be an unsigned 64-bit integer")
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
    return schedule


def _expected_prefill_crc(first_sequence: int) -> int:
    _need(1 <= first_sequence <= 0xFFFFFFFF,
          "BANKREADY first_seq must be a nonzero unsigned 32-bit value")
    marker = (PREFILL << 20) | (0x00050000 ^ ((first_sequence & 0xFFF) << 4))
    crc = 0
    for index in range(PREFILL_WORDS):
        crc = zlib.crc32(struct.pack("<I", marker ^ index), crc)
    return crc & 0xFFFFFFFF


def _row_sequence(first_sequence: int, row: int) -> int:
    sequence = (first_sequence + row) & 0xFFFFFFFF
    return sequence or 1


def signed10(value: int) -> int:
    """Decode a signed 10-bit two's-complement lane."""
    lane = value & 0x3FF
    return lane - 0x400 if lane & 0x200 else lane


def decode_row_q(payload: bytes) -> list[float]:
    """Decode 32 RMS complex-magnitude values directly from little-endian RAW32."""
    _need(len(payload) == PAYLOAD_BYTES,
          f"RAW32 payload must be exactly {PAYLOAD_BYTES} bytes")
    rows: list[float] = []
    for row in range(ROWS):
        total_squared = 0
        first_word = row * SAMPLES_PER_ROW * 4
        for sample in range(SAMPLES_PER_ROW):
            offset = first_word + sample * 4
            word = int.from_bytes(payload[offset:offset + 4], byteorder="little", signed=False)
            i_value = signed10(word)
            q_value = signed10(word >> 10)
            total_squared += i_value * i_value + q_value * q_value
        rows.append(math.sqrt(total_squared / SAMPLES_PER_ROW) / 512.0)
    return rows


def fixed_code_correlation(row_q: list[float]) -> tuple[float | None, float | None]:
    """Use the independent stdlib correlation routine; row 31 is never passed."""
    _need(len(row_q) == ROWS, "independent scorer requires all 32 rows")
    values = [float(value) for value in row_q[:CODE_ROWS]]
    _need(all(math.isfinite(value) for value in values),
          "rows 0..30 must contain finite q values")
    bits = [int(bit) for bit in CODE_BITS]
    try:
        signed = statistics.correlation(values, bits)
    except statistics.StatisticsError:
        signed = None
    absolute = None if signed is None else abs(signed)
    return signed, absolute


def _close_float(observed: Any, expected: float | None, label: str) -> None:
    if expected is None:
        _need(observed is None, f"production {label} must be null for a constant vector")
        return
    _need(isinstance(observed, (int, float)) and not isinstance(observed, bool) and
          math.isfinite(float(observed)) and
          math.isclose(float(observed), expected, rel_tol=SCORE_TOLERANCE,
                       abs_tol=SCORE_TOLERANCE),
          f"production {label} differs from independent replay by more than {SCORE_TOLERANCE:g}")


def _path_from_record(run_dir: Path, value: Any, label: str) -> Path:
    _need(isinstance(value, str) and value != "", f"{label} path is missing")
    relative = Path(value)
    _need(not relative.is_absolute() and len(relative.parts) == 1 and
          relative.name == value and value not in {".", ".."},
          f"{label} must be a direct filename under the run directory")
    resolved = (run_dir / relative).resolve()
    try:
        resolved.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise ReferenceError(f"{label} escapes the campaign directory") from exc
    return resolved


def _expect_info(info: Any, label: str) -> None:
    expected = {
        "firmware": "sdr8266-rawburst",
        "version": "BANK32-0.1.2",
        "chip": "ESP8266EX",
        "cpu_mhz": 80,
        "radio": "off",
        "raw32_bank_capable": True,
        "raw32_bank_rows": ROWS,
        "raw32_bank_samples_per_row": SAMPLES_PER_ROW,
        "raw32_bank_first_us": FIRST_ROW_US,
        "raw32_bank_period_us": ROW_PERIOD_US,
        "raw32_bank_metadata_bytes": METADATA_BYTES,
        "raw32_bank_time_sync": True,
        "raw32_bank_longcode_profile": True,
        "serial_baud": 115200,
        "serial_format": "8N1",
        "rx_pll_offset_units": 0,
    }
    _need(isinstance(info, dict), f"{label} is missing")
    for key, expected_value in expected.items():
        _need(info.get(key) == expected_value,
              f"{label} {key} differs from the fixed receiver profile")


def _validate_plan(plan: dict[str, Any]) -> list[dict[str, Any]]:
    _need(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
          "not a frozen long-code pilot preregistration")
    seed_text = plan.get("schedule_seed")
    _need(isinstance(seed_text, str) and re.fullmatch(r"[0-9A-F]{16}", seed_text) is not None,
          "frozen schedule seed must be 16 uppercase hexadecimal digits")
    schedule = _expected_schedule(int(seed_text, 16))
    _need(plan.get("schedule") == schedule,
          "plan schedule differs from the independent seeded 24-bank design")
    receiver = plan.get("receiver_profile")
    expected_receiver = {
        "firmware": "sdr8266-rawburst",
        "version": "BANK32-0.1.2",
        "cpu_mhz": 80,
        "baud": 115200,
        "channel": 1,
        "center_mhz": 2412,
        "rx_pll_offset_units": 0,
        "rows": ROWS,
        "samples_per_row": SAMPLES_PER_ROW,
        "rows_0_30_role": "fixed chips 0..30",
        "row_31_role": "guard only; excluded from score",
        "first_row_us": FIRST_ROW_US,
        "row_period_us": ROW_PERIOD_US,
        "maximum_row_lateness_us": MAX_ROW_LATENESS_US,
    }
    _need(isinstance(receiver, dict), "fixed receiver profile is missing")
    for key, expected_value in expected_receiver.items():
        _need(receiver.get(key) == expected_value,
              f"plan receiver profile {key} differs from BANK32-0.1.2")
    source = plan.get("source_profile")
    expected_source = {
        "firmware": "sdr8266-tx-fixed-2412",
        "version": "0.1.21",
        "protocol": 1,
        "chip": "ESP8266EX",
        "image_sha256": "21C74452627063A7196C37582053A726B266EC0D7051A0D337C2CAAFC0302E6B",
        "channel": 1,
        "center_mhz": 2412,
        "tone_k": 0,
        "apwr_code": 32,
        "profile": "fixed-long-code-pilot",
        "code_bits": CODE_BITS,
        "symbols": CODE_ROWS,
        "symbol_ms": 100,
        "total_ms": 3_100,
        "ask_mark": 32,
        "ask_space": 63,
        "space_gate": "on",
        "gate": "ASK",
        "max_symbol_lateness_us": 5_000,
        "sdk_timer_gate_deadline_ms": 3_300,
        "measured_rf_power": False,
    }
    _need(isinstance(source, dict), "fixed source profile is missing")
    for key, expected_value in expected_source.items():
        _need(source.get(key) == expected_value,
              f"plan source profile {key} differs from the fixed TX pilot")
    analysis = plan.get("analysis")
    expected_analysis = {
        "threshold": THRESHOLD,
        "alignment_search": False,
        "polarity_search": "absolute value only",
        "guard_row_31_included": False,
        "same_detector_applied_to": list(CONDITIONS),
        "receiver_outcomes": "separate; no pooling",
        "receiver_pass_rule": (
            "all 4 bounded-active scores >=0.80 and all 8 source-off/ARM-only "
            "scores <0.80 for that receiver"),
    }
    _need(isinstance(analysis, dict), "fixed analysis plan is missing")
    for key, expected_value in expected_analysis.items():
        _need(analysis.get(key) == expected_value,
              f"plan analysis {key} differs from the preregistered detector")
    artifacts = plan.get("artifacts", {})
    receiver_artifact = artifacts.get("receiver_target", {})
    _need(receiver_artifact.get("image_sha256") ==
          "7623135E21CBCD16953AA87D526FA856AE25F3325A30F5F9BA324C334282FB00",
          "plan is not bound to the frozen BANK32-0.1.2 receiver image")
    _need(len(schedule) == 24 and
          sum(row["condition"] == "bounded-active" for row in schedule) == 8,
          "independent schedule does not satisfy the fixed 24-bank/eight-active-event cap")
    return schedule


def _validate_bank(payload_path: Path, metadata_path: Path, receipt_path: Path,
                   record: dict[str, Any], expected: dict[str, Any],
                   run_dir: Path) -> dict[str, Any]:
    payload = payload_path.read_bytes()
    metadata = metadata_path.read_bytes()
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes.decode("utf-8"), object_pairs_hook=_unique_object)
    _need(isinstance(receipt, dict), "bank sidecar must be a JSON object")
    _need(receipt.get("schema") == BANK_SCHEMA and receipt.get("result") == "PASS" and
          receipt.get("error") is None and receipt.get("go_attempted") is True and
          receipt.get("radio_off_verified") is True,
          f"{expected['capture_id']} bank sidecar does not record a complete safe-off capture")
    _need(receipt.get("host_timing_scope") and "not a shared rf or sample clock" in
          str(receipt["host_timing_scope"]).lower() and
          receipt.get("device_timing_scope") and "cpu scheduling" in
          str(receipt["device_timing_scope"]).lower(),
          "bank receipt overstates host/device timebase")
    _need(len(payload) == PAYLOAD_BYTES and len(metadata) == METADATA_BYTES,
          f"{expected['capture_id']} raw data lengths differ from the 32x64 profile")
    payload_sha = _sha256(payload)
    metadata_sha = _sha256(metadata)
    payload_crc = zlib.crc32(payload) & 0xFFFFFFFF
    metadata_crc = zlib.crc32(metadata) & 0xFFFFFFFF
    _need(receipt.get("payload_sha256") == payload_sha and
          receipt.get("metadata_sha256") == metadata_sha,
          f"{expected['capture_id']} raw byte SHA-256 differs from its sidecar")
    _need(receipt.get("payload_crc32_host") == f"{payload_crc:08X}" and
          receipt.get("metadata_crc32_host") == f"{metadata_crc:08X}",
          f"{expected['capture_id']} independently recomputed raw CRC-32 differs")

    _expect_info(receipt.get("initial_info"), "initial receiver INFO")
    final_info = receipt.get("final_info")
    _need(isinstance(final_info, dict) and final_info.get("chip") == "ESP8266EX" and
          final_info.get("radio") == "off",
          "final receiver INFO does not positively establish radio-off")
    profile = receipt.get("bank_profile")
    expected_profile = {
        "version": "BANK32-0.1.2", "time_sync": True, "longcode_profile": True,
        "rows": ROWS, "samples_per_row": SAMPLES_PER_ROW,
        "metadata_bytes": METADATA_BYTES, "payload_bytes": PAYLOAD_BYTES,
        "first_us": FIRST_ROW_US, "period_us": ROW_PERIOD_US,
        "max_row_lateness_us": MAX_ROW_LATENESS_US,
    }
    _need(isinstance(profile, dict), "bank profile is missing")
    for key, value in expected_profile.items():
        _need(profile.get(key) == value, f"bank profile {key} differs from fixed settings")

    ready = receipt.get("ready")
    start = receipt.get("start")
    data = receipt.get("data")
    end = receipt.get("end")
    _need(all(isinstance(item, dict) for item in (ready, start, data, end)),
          "bank READY/START/DATA/END sidecar sections are required")
    first_sequence = ready.get("first_seq")
    _need(isinstance(first_sequence, int) and not isinstance(first_sequence, bool) and
          1 <= first_sequence <= 0xFFFFFFFF,
          "BANKREADY first_seq is invalid")
    nonce = ready.get("nonce")
    prefill_crc = _expected_prefill_crc(first_sequence)
    _need(isinstance(nonce, str) and re.fullmatch(r"[0-9A-F]{8}", nonce) is not None and
          receipt.get("nonce") == nonce and
          ready.get("rows") == ROWS and ready.get("samples") == SAMPLES_PER_ROW and
          ready.get("prefill") == "5AA" and ready.get("prefill_words") == PREFILL_WORDS and
          ready.get("prefill_mismatches") == 0 and ready.get("lease_ms") == READY_LEASE_MS and
          ready.get("prefill_crc32") == f"{prefill_crc:08X}",
          "BANKREADY does not match the independent profile/prefill model")
    _need(start.get("nonce") == nonce and start.get("first_seq") == first_sequence and
          start.get("rows") == ROWS and start.get("samples") == SAMPLES_PER_ROW and
          start.get("first_us") == FIRST_ROW_US and start.get("period_us") == ROW_PERIOD_US,
          "BANKSTART differs from the fixed row schedule")
    _need(data.get("first_seq") == first_sequence and data.get("rows") == ROWS and
          data.get("samples") == SAMPLES_PER_ROW and
          data.get("metadata_bytes") == METADATA_BYTES and
          data.get("payload_bytes") == PAYLOAD_BYTES and data.get("prefill") == "5AA" and
          data.get("metadata_crc32") == f"{metadata_crc:08X}" and
          data.get("payload_crc32") == f"{payload_crc:08X}",
          "BANKDATA counts/CRCs do not match independent raw-byte checks")
    end_gates = {
        "rows": ROWS, "changed": PREFILL_WORDS, "outside": 0, "guard": 0,
        "radio_off": 1, "prefill_words": PREFILL_WORDS,
        "prefill_mismatches": 0, "missed_deadlines": 0, "lease_ok": 1,
        "prefill_crc32": f"{prefill_crc:08X}",
    }
    for key, value in end_gates.items():
        observed = end.get(key)
        if key == "prefill_crc32" and isinstance(observed, int):
            observed = f"{observed:08X}"
        _need(observed == value, f"BANKEND {key} fails the fixed completion gate")

    parsed_rows: list[dict[str, int]] = []
    previous_start = -1
    for row in range(ROWS):
        start_us, end_us, elapsed_cycles, status_word, changed = struct.unpack_from(
            "<IIIII", metadata, row * 20)
        expected_start = FIRST_ROW_US + row * ROW_PERIOD_US
        lateness = start_us - expected_start
        _need(start_us > previous_start and lateness >= 0 and
              lateness <= MAX_ROW_LATENESS_US and
              start_us <= end_us and end_us - start_us < ROW_PERIOD_US and
              elapsed_cycles > 0 and status_word == ROW_STATUS_OK and
              changed == SAMPLES_PER_ROW,
              f"metadata row {row} violates the exact count/status/schedule profile")
        parsed_rows.append({
            "row": row,
            "start_us": start_us,
            "expected_start_us": expected_start,
            "lateness_us": lateness,
            "elapsed_cycles": elapsed_cycles,
            "status_word": status_word,
            "changed": changed,
            "capture_end_us": end_us,
        })
        previous_start = start_us
    _need(receipt.get("rows") == parsed_rows,
          "bank sidecar row metadata differs from independently decoded bytes")
    max_lateness = max(row["lateness_us"] for row in parsed_rows)
    acquisition_us = end.get("acquisition_us")
    end_lateness = end.get("max_lateness_us")
    _need(isinstance(acquisition_us, int) and
          parsed_rows[-1]["start_us"] < acquisition_us < MAX_RX_LEASE_US and
          isinstance(end_lateness, int) and 0 <= end_lateness <= MAX_ROW_LATENESS_US and
          end_lateness <= max_lateness and
          end.get("metadata_start_lateness_us_max") == max_lateness,
          "BANKEND CPU schedule/lease summary differs from independently decoded rows")
    integrity = receipt.get("integrity")
    required_integrity = {
        "metadata_crc32", "payload_crc32", "row_count", "row_status",
        "changed_count", "prefill_marker", "schedule_lateness", "firmware_end_gates",
    }
    _need(isinstance(integrity, dict) and required_integrity.issubset(integrity) and
          all(integrity[key] == "PASS" for key in required_integrity),
          "bank sidecar has a missing or failed integrity gate")

    mismatched_rows = []
    for row in range(ROWS):
        sequence = _row_sequence(first_sequence, row)
        marker = (PREFILL << 20) | (0x00050000 ^ ((sequence & 0xFFF) << 4))
        changed_samples = 0
        for sample in range(SAMPLES_PER_ROW):
            offset = (row * SAMPLES_PER_ROW + sample) * 4
            word = int.from_bytes(payload[offset:offset + 4], "little")
            marker_word = marker ^ sample
            changed_samples += word != marker_word
        if changed_samples != SAMPLES_PER_ROW:
            mismatched_rows.append(row)
    _need(not mismatched_rows,
          f"RAW32 payload retained prefill marker in row(s): {mismatched_rows}")

    files = receipt.get("files")
    _need(isinstance(files, dict), "bank sidecar file map is missing")
    expected_names = {
        "payload": payload_path.name,
        "metadata": metadata_path.name,
        "receipt": receipt_path.name,
    }
    for key, value in expected_names.items():
        _need(Path(str(files.get(key, ""))).name == value,
              f"bank sidecar {key} file name does not match archived input")

    source_state = _path_from_record(run_dir, record.get("source_state_file"), "source-state")
    source_state_value = _json(source_state, "source-state receipt")
    for key in ("capture_id", "sequence", "block", "receiver_alias", "condition"):
        _need(source_state_value.get(key) == expected.get(key),
              f"source-state {key} differs from the frozen schedule")
    _need(source_state_value.get("schedule_condition") == expected["condition"],
          "source-state scheduled condition differs from the frozen schedule")

    _need(record.get("capture_id") == expected["capture_id"] and
          record.get("sequence") == expected["sequence"] and
          record.get("block") == expected["block"] and
          record.get("receiver_alias") == expected["receiver_alias"] and
          record.get("condition") == expected["condition"],
          "run bank identity differs from independent schedule")
    artifact_map = record.get("artifacts")
    _need(isinstance(artifact_map, dict), "run bank has no artifact byte/hash manifest")
    archived = {
        "payload": payload_path,
        "metadata": metadata_path,
        "bank_receipt": receipt_path,
        "source_state": source_state,
    }
    digests: dict[str, dict[str, Any]] = {}
    for key, path in archived.items():
        spec = artifact_map.get(key)
        _need(isinstance(spec, dict) and spec.get("file") == path.name and
              spec.get("bytes") == path.stat().st_size and
              spec.get("sha256") == _sha256_file(path),
              f"run {key} artifact manifest differs from bytes on disk")
        digests[key] = {"bytes": path.stat().st_size, "sha256": _sha256_file(path)}

    q_values = decode_row_q(payload)
    signed_score, absolute_score = fixed_code_correlation(q_values)
    return {
        "capture_id": expected["capture_id"],
        "sequence": expected["sequence"],
        "receiver_alias": expected["receiver_alias"],
        "condition": expected["condition"],
        "first_sequence": first_sequence,
        "payload_sha256": payload_sha,
        "metadata_sha256": metadata_sha,
        "bank_receipt_sha256": _sha256(receipt_bytes),
        "row_q_values": q_values,
        "signed_correlation": signed_score,
        "absolute_correlation": absolute_score,
        "above_fixed_threshold": absolute_score is not None and absolute_score >= THRESHOLD,
        "integrity": "PASS",
    }


def _compare_production_row(production: Any, reference: dict[str, Any],
                            expected: dict[str, Any]) -> None:
    _need(isinstance(production, dict),
          f"production analysis has no row for {expected['capture_id']}")
    for key in ("capture_id", "sequence", "block", "receiver_alias", "condition"):
        _need(production.get(key) == expected.get(key),
              f"production analysis {key} differs from independent schedule")
    _need(production.get("acquisition_integrity") == "PASS",
          f"production analyzer did not mark {expected['capture_id']} acquisition PASS")
    metric = production.get("metric")
    _need(isinstance(metric, dict),
          f"production analyzer has no metric for {expected['capture_id']}")
    _close_float(production.get("signed_correlation"), reference["signed_correlation"],
                 f"{expected['capture_id']} signed correlation")
    _close_float(production.get("absolute_correlation"), reference["absolute_correlation"],
                 f"{expected['capture_id']} absolute correlation")
    _close_float(metric.get("signed_correlation"), reference["signed_correlation"],
                 f"{expected['capture_id']} metric signed correlation")
    _close_float(metric.get("absolute_correlation"), reference["absolute_correlation"],
                 f"{expected['capture_id']} metric absolute correlation")
    _need(production.get("above_fixed_threshold") == reference["above_fixed_threshold"] and
          metric.get("threshold") == THRESHOLD and
          metric.get("score_gate") == (
              "NOT-SCORED" if reference["absolute_correlation"] is None else
              "ABOVE-THRESHOLD" if reference["above_fixed_threshold"] else
              "AT-OR-BELOW-THRESHOLD"),
          f"production threshold classification differs for {expected['capture_id']}")
    _need(metric.get("code_bits") == CODE_BITS and metric.get("guard_row") == 31 and
          metric.get("guard_row_used") is False and
          metric.get("row_mapping") ==
          "rows 0..30 map directly to chips 0..30; no alignment search",
          f"production detector definition differs for {expected['capture_id']}")
    row_values = metric.get("row_q_values")
    _need(isinstance(row_values, list) and len(row_values) == ROWS,
          f"production analysis lacks all 32 q rows for {expected['capture_id']}")
    for index, (observed, independent) in enumerate(zip(row_values, reference["row_q_values"])):
        _need(isinstance(observed, dict) and observed.get("row") == index and
              observed.get("role") == ("pilot-chip" if index < CODE_ROWS else "guard"),
              f"production row {index} role differs from the fixed schedule")
        _close_float(observed.get("q_signed10"), independent,
                     f"{expected['capture_id']} row {index} q")
    _need(production.get("payload_sha256") == reference["payload_sha256"] and
          production.get("metadata_sha256") == reference["metadata_sha256"] and
          production.get("bank_receipt_sha256") == reference["bank_receipt_sha256"],
          f"production evidence hashes differ for {expected['capture_id']}")


def _compare_campaign_classification(
        analysis: dict[str, Any], schedule: list[dict[str, Any]],
        rows: list[dict[str, Any]], captured_count: int,
        replayed_scores: dict[str, float | None]) -> None:
    """Rebuild the frozen receiver/campaign threshold decisions from replayed scores."""
    complete = (captured_count == len(schedule) and
                all(row.get("acquisition_integrity") == "PASS" and
                    row.get("runner_row_result") == "PASS" for row in rows) and
                all(row.get("source_event_eligibility") == "PASS" and
                    row.get("runner_row_result") == "PASS" for row in rows))
    receiver_results: dict[str, dict[str, Any]] = {}
    for receiver in RECEIVERS:
        receiver_rows = [row for row in schedule if row["receiver_alias"] == receiver]
        cells: dict[str, dict[str, Any]] = {}
        for condition in CONDITIONS:
            selected = [row for row in receiver_rows if row["condition"] == condition]
            scores = [replayed_scores.get(row["capture_id"]) for row in selected]
            cells[condition] = {
                "condition": condition,
                "count": len(scores),
                "scores_absolute_correlation": scores,
                "all_above_or_equal_threshold": (
                    len(scores) == 4 and all(isinstance(score, (int, float)) and
                                            not isinstance(score, bool) and
                                            score >= THRESHOLD for score in scores)),
                "all_below_threshold": (
                    len(scores) == 4 and all(isinstance(score, (int, float)) and
                                            not isinstance(score, bool) and
                                            score < THRESHOLD for score in scores)),
            }
        active = cells["bounded-active"]["all_above_or_equal_threshold"]
        controls = (cells["source-off"]["all_below_threshold"] and
                    cells["arm-only"]["all_below_threshold"])
        receiver_pass = complete and active and controls
        disposition = "INCONCLUSIVE" if not complete else ("PASS" if receiver_pass else "FAIL")
        expected = {
            "result": disposition,
            "bank_count": 12,
            "condition_cells": cells,
            "bounded_active_all_detected": active,
            "source_off_and_arm_only_all_below_threshold": controls,
            "pooled_with_other_receiver": False,
        }
        receiver_results[receiver] = expected

    score_gate = "INCONCLUSIVE" if not complete else (
        "PASS" if all(item["result"] == "PASS" for item in receiver_results.values())
        else "FAIL")
    source_association = "INCONCLUSIVE" if not complete else score_gate
    _need(analysis.get("scientific_score_gate") == score_gate and
          analysis.get("source_association") == source_association,
          "production campaign score/source classification differs from independent replay")
    observed_receivers = analysis.get("receiver_results")
    _need(isinstance(observed_receivers, dict) and set(observed_receivers) == set(RECEIVERS),
          "production campaign receiver classification is incomplete")
    for receiver, expected in receiver_results.items():
        observed = observed_receivers[receiver]
        _need(isinstance(observed, dict), f"receiver {receiver} result must be an object")
        for key in ("result", "bank_count", "bounded_active_all_detected",
                    "source_off_and_arm_only_all_below_threshold", "pooled_with_other_receiver"):
            _need(observed.get(key) == expected[key],
                  f"production receiver {receiver} classification {key} differs from replay")
        observed_cells = observed.get("condition_cells")
        _need(isinstance(observed_cells, dict) and set(observed_cells) == set(CONDITIONS),
              f"receiver {receiver} condition cells are incomplete")
        for condition, expected_cell in expected["condition_cells"].items():
            observed_cell = observed_cells[condition]
            _need(isinstance(observed_cell, dict),
                  f"receiver {receiver} {condition} cell must be an object")
            for key in ("condition", "count", "all_above_or_equal_threshold", "all_below_threshold"):
                _need(observed_cell.get(key) == expected_cell[key],
                      f"production receiver {receiver} {condition} {key} differs from replay")
            observed_scores = observed_cell.get("scores_absolute_correlation")
            _need(isinstance(observed_scores, list) and
                  len(observed_scores) == len(expected_cell["scores_absolute_correlation"]),
                  f"receiver {receiver} {condition} score list differs from replay")
            for index, (observed_score, expected_score) in enumerate(zip(
                    observed_scores, expected_cell["scores_absolute_correlation"])):
                _close_float(observed_score, expected_score,
                             f"receiver {receiver} {condition} score {index}")
    if complete:
        expected_result = ("PASS" if score_gate == "PASS" and
                           analysis.get("restoration_gate") == "PASS" else "FAIL")
    else:
        expected_result = ("FAIL" if analysis.get("restoration_gate") == "FAIL"
                           else "INCONCLUSIVE")
    _need(analysis.get("result") == expected_result,
          "production campaign result differs from independent score/restoration gates")


def verify_campaign(plan_path: Path, run_path: Path, analysis_path: Path) -> dict[str, Any]:
    plan_path = _repo_file(plan_path, "preregistration")
    run_path = _repo_file(run_path, "run receipt")
    analysis_path = analysis_path.resolve()
    plan_bytes = plan_path.read_bytes()
    run_bytes = run_path.read_bytes()
    analysis_bytes = analysis_path.read_bytes()
    plan = _json(plan_path, "preregistration")
    run = _json(run_path, "run receipt")
    analysis = _json(analysis_path, "campaign analysis")
    schedule = _validate_plan(plan)
    plan_sha = _sha256(plan_bytes)
    run_sha = _sha256(run_bytes)
    _need(run.get("schema") == RUN_SCHEMA and
          run.get("preregistration_sha256") == plan_sha and
          run.get("schedule") == schedule,
          "run receipt does not bind the exact independent plan/schedule")
    _need(analysis.get("schema") == ANALYSIS_SCHEMA and
          analysis.get("preregistration_sha256") == plan_sha and
          analysis.get("run_sha256") == run_sha and
          analysis.get("preregistration_file") == _relative(plan_path) and
          analysis.get("run_file") == _relative(run_path) and
          analysis.get("threshold") == THRESHOLD,
          "production analysis does not bind exact plan/run inputs and threshold")
    fixed = analysis.get("fixed_detector")
    _need(isinstance(fixed, dict) and fixed.get("statistic") == "absolute Pearson correlation" and
          fixed.get("rows_scored") == "0..30" and
          fixed.get("row_mapping") == "row 0 to chip 0; no alignment search" and
          fixed.get("row_31") == "guard only; excluded" and
          fixed.get("same_detector_all_conditions") is True,
          "production analysis detector description differs from the fixed experiment")
    per_capture = analysis.get("per_capture")
    _need(isinstance(per_capture, list) and len(per_capture) == len(schedule),
          "production analysis must contain all 24 scheduled rows")
    for item, expected in zip(per_capture, schedule):
        for key in ("sequence", "block", "receiver_alias", "condition", "capture_id"):
            _need(item.get(key) == expected.get(key),
                  f"production analysis {key} differs from the independent schedule")

    run_dir = run_path.parent.resolve()
    records = run.get("banks")
    _need(isinstance(records, list) and len(records) <= len(schedule),
          "run bank list is invalid or exceeds the frozen schedule")
    references: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for index, record in enumerate(records):
        expected = schedule[index]
        _need(isinstance(record, dict), f"run bank record {index} must be an object")
        for key in ("sequence", "block", "receiver_alias", "condition", "capture_id"):
            _need(record.get(key) == expected.get(key),
                  f"run record {index} {key} differs from the independent schedule")
        production = per_capture[index]
        paths: dict[str, Path] = {}
        for field, label in (("payload_file", "payload"), ("metadata_file", "metadata"),
                             ("bank_receipt_file", "bank receipt")):
            paths[field] = _path_from_record(run_dir, record.get(field), label)
        present = [path.is_file() for path in paths.values()]
        if not all(present):
            _need(production.get("acquisition_integrity") != "PASS" and
                  production.get("metric") is None,
                  f"production analysis scored {expected['capture_id']} without all raw inputs")
            errors.append({"capture_id": expected["capture_id"], "status": "INCOMPLETE"})
            continue
        try:
            reference = _validate_bank(
                paths["payload_file"], paths["metadata_file"],
                paths["bank_receipt_file"], record, expected, run_dir)
            _compare_production_row(production, reference, expected)
        except (OSError, UnicodeError, json.JSONDecodeError, ReferenceError,
                statistics.StatisticsError, ValueError) as exc:
            errors.append({"capture_id": expected["capture_id"],
                           "status": "FAIL", "error": str(exc)})
            continue
        references.append(reference)

    for index in range(len(records), len(schedule)):
        production = per_capture[index]
        _need(production.get("result") == "NOT-RUN" and
              production.get("acquisition_integrity") is None and
              production.get("metric") is None,
              f"production analysis fabricated a score for unrun {schedule[index]['capture_id']}")
        errors.append({"capture_id": schedule[index]["capture_id"], "status": "NOT-RUN"})

    if len(references) == len(schedule) and not errors:
        try:
            _compare_campaign_classification(
                analysis, schedule, per_capture, len(records),
                {row["capture_id"]: row["absolute_correlation"] for row in references},
            )
        except ReferenceError as exc:
            errors.append({"status": "FAIL", "error": str(exc)})
    elif analysis.get("scientific_score_gate") != "INCONCLUSIVE":
        errors.append({"status": "FAIL",
                       "error": "production analysis claimed a complete campaign without 24 independently replayed banks"})

    if errors:
        overall = "FAIL" if any(item["status"] == "FAIL" for item in errors) else "INCOMPLETE"
    elif len(references) == len(schedule):
        overall = "PASS"
    else:
        overall = "INCOMPLETE"
    return {
        "schema": SCHEMA,
        "result": overall,
        "verification_scope": (
            "independent raw-byte integrity, metadata/schedule validation, fixed "
            "rows 0..30 signed-10 q/correlation replay, and agreement with the "
            "production analysis metrics and classifications"),
        "not_revalidated_by_this_verifier": [
            "Board B ARM/START/STOP acknowledgments and source-event eligibility",
            "A/B/C restoration, image readback, and final radio-off receipts",
        ],
        "campaign_gate_relationship": (
            "This PASS means independent acquisition/score replay only. Overall "
            "campaign PASS still requires production acquisition, source-event, "
            "score, and restoration gates to pass."),
        "reference_method": (
            "independent stdlib RAW32 little-endian decode, signed-10 RMS q, and "
            "statistics.correlation over fixed rows 0..30"),
        "verifier_source_sha256": _sha256_file(Path(__file__).resolve()),
        "code_bits": CODE_BITS,
        "threshold": THRESHOLD,
        "score_tolerance": SCORE_TOLERANCE,
        "plan_sha256": plan_sha,
        "run_sha256": run_sha,
        "analysis_core_sha256": _sha256(analysis_bytes),
        "capture_count_in_run": len(records),
        "captures_replayed": len(references),
        "captures_missing_or_unrun": sum(item["status"] in {"INCOMPLETE", "NOT-RUN"}
                                          for item in errors),
        "capture_references": references,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify_campaign(args.plan, args.run, args.analysis)
    except (OSError, UnicodeError, json.JSONDecodeError, ReferenceError,
            statistics.StatisticsError, ValueError) as exc:
        report = {"schema": SCHEMA, "result": "FAIL", "errors": [
            {"type": type(exc).__name__, "error": str(exc)}]}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
