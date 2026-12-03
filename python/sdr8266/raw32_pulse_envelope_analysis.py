"""Replay and analyze a row-timed RAW32 bounded-source bank experiment.

This module rechecks capture lineage and independently maps each ESP8266
``micros()`` clock to host monotonic time. It classifies complete firmware
capture transactions against bounded transmitter gate-register write/readback
intervals. This does not identify the PHY sample aperture or an RF edge.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import struct
import zlib
from pathlib import Path
from typing import Any

from .duplex_clock_alignment import (
    DeviceClockMap,
    MappedDeviceInterval,
    MappedTimestamp,
    classify_mapped_interval,
)


PLAN_SCHEMA = "sdr8266-raw32-pulse-envelope-preregistration/3"
RUN_SCHEMA = "sdr8266-raw32-pulse-envelope-run/2"
BANK_SCHEMA = "sdr8266-raw32-bank-capture/1"
DUPLEX_SCHEMA = "sdr8266-raw32-pulse-envelope-bank/2"
ANALYSIS_SCHEMA = "sdr8266-raw32-pulse-envelope-analysis/3"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ROWS = 32
WORDS_PER_ROW = 64
SAMPLE_COUNT = ROWS * WORDS_PER_ROW
PAYLOAD_BYTES = SAMPLE_COUNT * 4
METADATA_ROW = struct.Struct("<IIIII")
EXPECTED_STATUS = (WORDS_PER_ROW + 1) << 16 | WORDS_PER_ROW
EXPECTED_FIRST_US = 1_000
EXPECTED_PERIOD_US = 3_000
EXPECTED_METADATA_BYTES = ROWS * METADATA_ROW.size
MAX_ROW_LATENESS_US = 1_000
MAX_TX_LATENESS_US = 2_000
CONDITIONS = ("source-off", "arm-only", "bounded-active")
EXPECTED_PRE_GATE_ACK = "TX_BURST_ACK profile=4x10ms gate=off"
EXPECTED_GATE_ON_ACK = "TX_BURST_STARTED profile=4x10ms gate_on_readback=1"
EXPECTED_START_COMMAND = "TX START; emitted only when condition=bounded-active"
EXPECTED_START_ORDER = "ARM after BANKREADY; TX START is not before receiver BANKSTART plus 2 ms"
EXPECTED_COVERAGE_FAILURE_POLICY = (
    "row-coverage minima are a fixed post-run interpretation gate; continue the preassigned "
    "balanced schedule after a valid bank even if later analysis finds insufficient coverage; "
    "report INCONCLUSIVE-TIMING-COVERAGE without replacement rows")
EXPECTED_GATE_OFFSETS_US = (0, 10_000, 20_000, 30_000,
                            40_000, 50_000, 60_000, 70_000)
EXPECTED_GATE_STATES = (True, False, True, False, True, False, True, False)
EXPECTED_ANALYSIS_DESIGN = {
    "row_metric": "signed-10 q64 computed independently for each 64-word row",
    "primary_display": "retain all 32 q64 values and classify each whole capture transaction as inside-observed-on-envelope, inside-observed-gap-envelope, ambiguous, or outside-pattern; on/gap labels are conditional on affine clock maps and empirical envelopes, not formal timing guarantees",
    "paired_contrasts": "within each receiver and randomized block, compare active-bank median q64 in rows inside the observed on envelope with rows inside the observed gap envelope and with source-off/arm-only pseudo-schedule controls aligned to that block's realized active TX START command-write offset from BANKSTART",
    "pulse_gap_summary": "align separately fitted receiver/source micros clocks to host monotonic time; classify only complete capture intervals that clear empirical clock-map and register-edge uncertainty",
    "relative_phase": "not aligned; CPU-clock ordering does not provide an RF/sample clock or sample phase",
    "host_timing_gate": "bounded TX gate-register readback ACK must arrive within 0..15 ms of the host receiving BANKSTART; host ordering only, not an RF edge",
    "replicate_unit": "one complete bank; its 32 rows are nested observations, not independent replicates",
    "timing_coverage_gate": "post-run interpretation gate: each of 24 banks must contain at least four rows inside the observed on envelope and four inside the observed gap envelope; every on bank's four pulses and three in-train gaps must have at least one row within the matching observed envelope; otherwise timing disposition is INCONCLUSIVE-TIMING-COVERAGE",
    "source_association_gate": "for each receiver, active on-minus-gap q64 must be positive and exceed both matched control contrasts in at least three of four blocks; descriptive screen only, not a significance test",
    "clock_quality_gate": "each device empirical timing envelope <=1.25 ms and active receiver-plus-source envelope <=2.5 ms; require at least two pre-bank and two post-bank SYNC exchanges per device",
    "thresholds": "do not reuse full-record q=0.16 or the exploratory r threshold",
    "rf_and_clock_scope": (
        "maps firmware CPU clocks only; no RF-edge, carrier, RF-power, sample-aperture, sample-rate, or RF/sample-clock calibration"),
}
EXPECTED_SOURCE_ASSOCIATION_SCOPE = (
    "descriptive signed-10 code-domain association between q64 capture transactions and firmware gate-register states; no RF/sample aperture or RF-output claim")


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _crc32(data: bytes) -> str:
    return f"{zlib.crc32(data) & 0xFFFFFFFF:08X}"


def _child_path(base: Path, name: Any, label: str) -> Path:
    if not isinstance(name, str) or not name or Path(name).name != name:
        raise ValueError(f"{label} must be a single file name")
    path = (base / name).resolve()
    try:
        path.relative_to(base.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory") from exc
    if not path.is_file():
        raise ValueError(f"{label} is missing: {path.name}")
    return path


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _verify_frozen_analysis_design(
        plan: dict[str, Any]) -> tuple[dict[str, Any], str, str, float]:
    analysis_plan = plan.get("analysis_plan", {})
    _require(isinstance(analysis_plan, dict) and
             all(analysis_plan.get(key) == value
                 for key, value in EXPECTED_ANALYSIS_DESIGN.items()),
             "frozen analysis plan differs from the row-timed gate-association design")
    _require(plan.get("coverage_failure_policy") == EXPECTED_COVERAGE_FAILURE_POLICY and
             plan.get("post_run_interpretation_gates") ==
             [EXPECTED_COVERAGE_FAILURE_POLICY],
             "frozen coverage policy differs from the post-run interpretation gate")
    gates = plan.get("interpretation_gates", {})
    _require(isinstance(gates, dict) and
             gates.get("source_association") == EXPECTED_SOURCE_ASSOCIATION_SCOPE,
             "frozen source-association gate permits an unregistered phase claim")
    source = plan.get("source_profile_during_run", {})
    _require(isinstance(source, dict), "frozen source profile must be an object")
    pre_ack = source.get("pre_gate_ack", {})
    gate_ack = source.get("post_gate_readback_ack", {})
    max_delay_ms = source.get("max_bankstart_to_gate_ack_ms")
    _require(source.get("firmware") == "sdr8266-tx-fixed-2412" and
             source.get("version") == "0.1.24" and
             source.get("cpu_mhz") == 80 and source.get("serial_baud") == 115200 and
             source.get("channel") == 1 and source.get("center_mhz") == 2412 and
             source.get("tone_k") == 0 and source.get("ask_code") == 63 and
             source.get("apwr_code") == 32 and
             source.get("measured_rf_power") is False and
             source.get("start_command") == EXPECTED_START_COMMAND and
             source.get("pulse_on_ms") == 10 and source.get("pulse_gap_ms") == 10 and
             source.get("pulse_count") == 4 and
             source.get("nominal_active_duration_ms") == 70 and
             source.get("aggregate_gate_on_ms") == 40 and
             source.get("hard_stop_ms") == 100 and
             source.get("max_gate_readback_lateness_us") == MAX_TX_LATENESS_US and
             source.get("gate_trace_clock") == "micros_gate_readback" and
             source.get("start_order") == EXPECTED_START_ORDER and
             source.get("host_gate_on_ack_is_rf_edge_verification") is False and
             isinstance(max_delay_ms, (int, float)) and
             not isinstance(max_delay_ms, bool) and max_delay_ms == 15.0 and
             source.get("minimum_tx_start_delay_after_bankstart_ms") == 2.0 and
             source.get("max_single_sync_uncertainty_ns") == 1_250_000 and
             source.get("max_combined_sync_uncertainty_ns") == 2_500_000,
             "frozen TX 0.1.24 timing profile differs from its bounded method")
    _require(isinstance(pre_ack, dict) and isinstance(gate_ack, dict) and
             pre_ack.get("wire_line_body") == EXPECTED_PRE_GATE_ACK and
             pre_ack.get("emitted_before_first_gate_enable") is True and
             pre_ack.get("wire_bytes_including_terminator") ==
                len(EXPECTED_PRE_GATE_ACK.encode("ascii")) + 2 and
             gate_ack.get("wire_line_body") == EXPECTED_GATE_ON_ACK and
             gate_ack.get("emitted_after_gate_register_on_readback") is True and
             gate_ack.get("wire_bytes_including_terminator") ==
                len(EXPECTED_GATE_ON_ACK.encode("ascii")) + 2,
             "frozen TX pre-gate/gate-readback ACK definitions differ from 0.1.24")
    return source, EXPECTED_PRE_GATE_ACK, EXPECTED_GATE_ON_ACK, float(max_delay_ms)


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 1024 if value & 0x200 else value


def q64_rows(payload: bytes) -> tuple[float, ...]:
    """Compute 32 non-overlapping q values from signed-10 I/Q code pairs."""
    if not isinstance(payload, bytes) or len(payload) != PAYLOAD_BYTES:
        raise ValueError(f"RAW32 payload must be exactly {PAYLOAD_BYTES} bytes")
    words = tuple(item[0] for item in struct.iter_unpack("<I", payload))
    values: list[float] = []
    for first in range(0, SAMPLE_COUNT, WORDS_PER_ROW):
        squares = []
        for word in words[first:first + WORDS_PER_ROW]:
            i_code = _signed10(word)
            q_code = _signed10(word >> 10)
            squares.append(i_code * i_code + q_code * q_code)
        values.append(math.sqrt(math.fsum(squares) / WORDS_PER_ROW) / 512.0)
    return tuple(values)


def _check_schedule(plan: dict[str, Any], run: dict[str, Any]) -> dict[tuple[str, int, str], dict[str, Any]]:
    schedule = plan.get("schedule")
    run_schedule = run.get("schedule")
    banks = run.get("banks")
    _require(isinstance(schedule, list) and len(schedule) == 24,
             "plan must contain the fixed 24-bank schedule")
    _require(run_schedule == schedule, "run schedule differs from frozen plan")
    _require(isinstance(banks, list) and len(banks) == 24,
             "run must contain exactly 24 completed banks")
    expected: dict[tuple[str, int, str], dict[str, Any]] = {}
    indices: set[int] = set()
    for item in schedule:
        _require(isinstance(item, dict), "plan schedule entries must be objects")
        receiver = item.get("receiver")
        condition = item.get("condition")
        block = item.get("block", item.get("replicate"))
        index = item.get("bank_index")
        _require(receiver in {"A", "C"} and condition in CONDITIONS,
                 "schedule contains an unsupported receiver or condition")
        _require(isinstance(block, int) and not isinstance(block, bool) and 1 <= block <= 4,
                 "schedule block must be an integer in 1..4")
        _require(isinstance(index, int) and not isinstance(index, bool) and index > 0,
                 "schedule bank_index must be a positive integer")
        cell = (receiver, block, condition)
        _require(cell not in expected, f"duplicate schedule cell: {cell}")
        _require(index not in indices, f"duplicate bank_index: {index}")
        indices.add(index)
        expected[cell] = item
    _require(indices == set(range(1, 25)), "schedule bank indexes must be exactly 1..24")
    _require(len(expected) == 24, "schedule must contain one of each fixed cell")

    run_by_cell: dict[tuple[str, int, str], dict[str, Any]] = {}
    run_indices: set[int] = set()
    for row in banks:
        _require(isinstance(row, dict), "run bank entries must be objects")
        receiver = row.get("receiver")
        condition = row.get("condition")
        block = row.get("block", row.get("replicate"))
        index = row.get("bank_index")
        cell = (receiver, block, condition)
        _require(row.get("result") == "PASS", f"bank {index} did not pass")
        _require(cell in expected and
                 all(row.get(key) == value for key, value in expected[cell].items()),
                 f"run bank {index} does not bind to its planned schedule cell")
        _require(index not in run_indices, f"duplicate completed bank_index: {index}")
        run_indices.add(index)
        run_by_cell[cell] = row
    _require(run_indices == set(range(1, 25)), "run indexes must be exactly 1..24")
    _require(set(run_by_cell) == set(expected), "run does not contain every scheduled cell")
    return run_by_cell


def _bank_marker(sequence: int, sample_index: int) -> int:
    seq = sequence & 0xFFFFFFFF
    if seq == 0:
        seq = 1
    return ((0x5AA << 20) | (0x00050000 ^ ((seq & 0xFFF) << 4))) ^ sample_index


def _verify_bank(payload: bytes, metadata: bytes, sidecar: dict[str, Any], *,
                 receiver_version: str) -> list[dict[str, int]]:
    _require(sidecar.get("schema") == BANK_SCHEMA, "bank sidecar schema mismatch")
    _require(sidecar.get("result") == "PASS", "bank sidecar result is not PASS")
    _require(len(payload) == PAYLOAD_BYTES, "bank payload length mismatch")
    _require(len(metadata) == ROWS * METADATA_ROW.size, "bank metadata length mismatch")
    _require(sidecar.get("payload_sha256", "").upper() == _sha256(payload),
             "bank sidecar payload SHA-256 mismatch")
    _require(sidecar.get("metadata_sha256", "").upper() == _sha256(metadata),
             "bank sidecar metadata SHA-256 mismatch")
    payload_crc = _crc32(payload)
    metadata_crc = _crc32(metadata)
    _require(sidecar.get("payload_crc32_host", "").upper() == payload_crc,
             "bank sidecar host payload CRC-32 mismatch")
    _require(sidecar.get("metadata_crc32_host", "").upper() == metadata_crc,
             "bank sidecar host metadata CRC-32 mismatch")
    data = sidecar.get("data", {})
    _require(isinstance(data, dict), "bank DATA header is missing")
    _require(data.get("payload_crc32", "").upper() == payload_crc and
             data.get("metadata_crc32", "").upper() == metadata_crc,
             "bank DATA header CRC-32 does not match its artifacts")
    profile = sidecar.get("bank_profile", {})
    _require(profile == {"rows": ROWS, "samples_per_row": WORDS_PER_ROW,
                         "metadata_bytes": len(metadata), "payload_bytes": len(payload),
                         "first_us": EXPECTED_FIRST_US,
                         "period_us": EXPECTED_PERIOD_US,
                         "max_row_lateness_us": MAX_ROW_LATENESS_US,
                         "version": receiver_version, "time_sync": True} and
             len(metadata) == EXPECTED_METADATA_BYTES,
             "bank profile differs from the fixed 32x64 design")
    ready = sidecar.get("ready", {})
    start = sidecar.get("start", {})
    _require(isinstance(ready, dict) and isinstance(start, dict),
             "bank READY/START metadata is missing")
    _require(ready.get("rows") == ROWS and ready.get("samples") == WORDS_PER_ROW and
             start.get("rows") == ROWS and start.get("samples") == WORDS_PER_ROW and
             start.get("first_us") == EXPECTED_FIRST_US and
             start.get("period_us") == EXPECTED_PERIOD_US and
             ready.get("nonce") == start.get("nonce") and
             ready.get("first_seq") == start.get("first_seq"),
             "bank READY/START profile mismatch")
    _require(data.get("rows") == ROWS and data.get("samples") == WORDS_PER_ROW and
             data.get("first_seq") == ready.get("first_seq") and
             data.get("payload_bytes") == PAYLOAD_BYTES and
             data.get("metadata_bytes") == len(metadata),
             "bank DATA header dimensions/sequence differ from the fixed profile")
    end = sidecar.get("end", {})
    _require(isinstance(end, dict) and end.get("rows") == ROWS and
             end.get("changed") == SAMPLE_COUNT and end.get("outside") == 0 and
             end.get("guard") == 0 and end.get("radio_off") == 1 and
             end.get("lease_ok") == 1 and end.get("missed_deadlines") == 0 and
             end.get("prefill_mismatches") == 0,
             "bank END integrity, lease, or receiver-off gate failed")
    _require(isinstance(end.get("epoch_us"), int) and
             not isinstance(end.get("epoch_us"), bool) and
             0 <= end["epoch_us"] <= 0xFFFFFFFF,
             "bank END lacks the absolute receiver CPU-clock epoch")
    schedule_timing = sidecar.get("schedule_timing", {})
    _require(isinstance(schedule_timing, dict) and
             0 <= schedule_timing.get("firmware_wait_release_max_lateness_us", -1)
             <= MAX_ROW_LATENESS_US and
             0 <= schedule_timing.get("row_metadata_start_max_lateness_us", -1)
             <= MAX_ROW_LATENESS_US and
             schedule_timing.get("row_metadata_start_max_lateness_us", -1) >=
             schedule_timing.get("firmware_wait_release_max_lateness_us", 0),
             "bank CPU-local timing bounds or checkpoint order failed")
    integrity = sidecar.get("integrity", {})
    _require(isinstance(integrity, dict) and
             set(integrity) == {"metadata_crc32", "payload_crc32", "row_count",
                                "row_status", "changed_count", "prefill_marker",
                                "schedule_lateness", "firmware_end_gates"} and
             all(value == "PASS" for value in integrity.values()),
             "bank sidecar integrity gates are incomplete or failed")
    _require(sidecar.get("radio_off_verified") is True and
             sidecar.get("initial_info", {}).get("version") == receiver_version and
             sidecar.get("final_info", {}).get("version") == receiver_version and
             sidecar.get("initial_info", {}).get("raw32_bank_time_sync") is True and
             sidecar.get("final_info", {}).get("radio") == "off",
             "bank final receiver INFO did not verify radio off")

    listed_rows = sidecar.get("rows")
    _require(isinstance(listed_rows, list) and len(listed_rows) == ROWS,
             "bank sidecar must contain 32 rows")
    first_seq = ready.get("first_seq")
    _require(isinstance(first_seq, int) and not isinstance(first_seq, bool) and first_seq > 0,
             "bank first sequence is invalid")
    decoded: list[dict[str, int]] = []
    previous_start = -1
    for row_index in range(ROWS):
        start_us, capture_end_us, elapsed_cycles, status, changed = METADATA_ROW.unpack_from(
            metadata, row_index * METADATA_ROW.size)
        expected_start = EXPECTED_FIRST_US + row_index * EXPECTED_PERIOD_US
        lateness = start_us - expected_start
        _require(start_us > previous_start and start_us < capture_end_us and
                 capture_end_us - start_us < 100_000 and elapsed_cycles > 0 and
                 0 <= lateness <= MAX_ROW_LATENESS_US and status == EXPECTED_STATUS and
                 changed == WORDS_PER_ROW,
                 f"raw metadata row {row_index} failed timing/status/count checks")
        previous_start = start_us
        listed = listed_rows[row_index]
        expected_row = {"row": row_index, "start_us": start_us,
                        "capture_end_us": capture_end_us,
                        "expected_start_us": expected_start, "lateness_us": lateness,
                        "elapsed_cycles": elapsed_cycles, "status_word": status,
                        "changed": changed}
        _require(isinstance(listed, dict) and all(listed.get(k) == v for k, v in expected_row.items()),
                 f"bank sidecar row {row_index} differs from binary metadata")
        base = row_index * WORDS_PER_ROW * 4
        for sample_index in range(WORDS_PER_ROW):
            (word,) = struct.unpack_from("<I", payload, base + sample_index * 4)
            expected_marker = _bank_marker(first_seq + row_index, sample_index)
            _require(word != expected_marker,
                     f"payload row {row_index} sample {sample_index} retained the prefill marker")
        decoded.append(expected_row)
    _require(end.get("metadata_start_lateness_us_max") ==
             max(row["lateness_us"] for row in decoded),
             "bank END metadata lateness summary differs from raw metadata")
    return decoded


def _verify_duplex(duplex: dict[str, Any], *, receiver: str, condition: str,
                   receiver_identity: str, source_identity: str,
                   receiver_firmware: str, receiver_version: str,
                   source_firmware: str, source_version: str,
                   source_profile: dict[str, Any]) -> None:
    _require(duplex.get("schema") == DUPLEX_SCHEMA and duplex.get("result") == "PASS",
             "duplex receipt did not pass its schema/result gate")
    _require(duplex.get("condition") == condition and
             duplex.get("receiver", {}).get("alias") == receiver and
             duplex.get("source", {}).get("alias") == "B" and
             duplex.get("receiver", {}).get("usb_identity_sha256", "").upper() == receiver_identity and
             duplex.get("source", {}).get("usb_identity_sha256", "").upper() == source_identity and
             duplex.get("receiver", {}).get("firmware") == receiver_firmware and
             duplex.get("receiver", {}).get("version") == receiver_version and
             duplex.get("source", {}).get("firmware") == source_firmware and
             duplex.get("source", {}).get("version") == source_version,
             "duplex receipt does not bind the planned board identities/condition")
    _require(duplex.get("capture_result") == "PASS" and
             duplex.get("capture", {}).get("result") == "PASS" and
             duplex.get("source_control_result") == "PASS",
             "duplex capture or source-control gate failed")
    _require(duplex.get("controlled_tx_operator_enabled") is True,
             "duplex receipt lacks the explicit operator TX authorization gate")
    sync = duplex.get("clock_sync", {})
    _require(isinstance(sync, dict) and sync.get("schema") ==
             "sdr8266-duplex-cpu-clock-sync/1" and sync.get("quality_gate") == "PASS" and
             sync.get("scope") ==
                "software CPU clocks only; not RF/sample-clock alignment or RF edge measurement",
             "duplex receipt lacks the frozen CPU-clock timing gate")
    sync_devices = (("source", "T", "TX SYNC\\n"),
                    ("receiver", "R", "SYNC\\n"))
    for name, marker, command in sync_devices:
        device_sync = sync.get(name, {})
        _require(isinstance(device_sync, dict) and
                 device_sync.get("marker") == marker and
                 device_sync.get("command_ascii") == command and
                 len(device_sync.get("pre_exchanges", [])) >= 2 and
                 len(device_sync.get("post_exchanges", [])) >= 2 and
                 isinstance(device_sync.get("fit"), dict),
                 f"{name} SYNC exchanges do not bracket the bank")
    control = duplex.get("source_control", {})
    _require(isinstance(control, dict) and control.get("source_event_passed") is True and
             control.get("initial_radio_off_verified") is True and
             control.get("radio_off_verified") is True and
             control.get("initial_info", {}).get("firmware") == source_firmware and
             control.get("initial_info", {}).get("version") == source_version and
             control.get("final_info", {}).get("firmware") == source_firmware and
             control.get("final_info", {}).get("version") == source_version and
             control.get("final_info", {}).get("radio") == "off",
             "source-control receipt does not confirm initial/final radio-off state")
    capture = duplex.get("capture", {})
    host_timing = capture.get("host_timing", {})
    bankready_ns = host_timing.get("bankready_line_received_monotonic_ns")
    bankstart_ns = host_timing.get("bankstart_line_received_monotonic_ns")
    bankend_ns = host_timing.get("bankend_line_received_monotonic_ns")
    _require(all(isinstance(value, int) and not isinstance(value, bool) and value > 0
                 for value in (bankready_ns, bankstart_ns, bankend_ns)) and
             bankready_ns < bankstart_ns < bankend_ns,
             "receiver host READY/START/END ordering is missing or invalid")
    for name, _, _ in sync_devices:
        device_sync = sync[name]
        pre = device_sync["pre_exchanges"]
        post = device_sync["post_exchanges"]
        _require(all(isinstance(row, dict) and
                     isinstance(row.get("host_send_perf_counter_ns"), int) and
                     isinstance(row.get("host_receive_perf_counter_ns"), int) and
                     row["host_send_perf_counter_ns"] <=
                        row["host_receive_perf_counter_ns"] <= bankready_ns
                     for row in pre),
                 f"{name} pre-bank SYNC exchanges do not precede receiver BANKREADY")
        _require(all(isinstance(row, dict) and
                     isinstance(row.get("host_send_perf_counter_ns"), int) and
                     isinstance(row.get("host_receive_perf_counter_ns"), int) and
                     bankend_ns <= row["host_send_perf_counter_ns"] <=
                        row["host_receive_perf_counter_ns"]
                     for row in post),
                 f"{name} post-bank SYNC exchanges do not follow receiver BANKEND")
    source_stop_ns = control.get("stop_response_received_monotonic_ns")
    if isinstance(source_stop_ns, int) and not isinstance(source_stop_ns, bool):
        _require(all(row["host_send_perf_counter_ns"] >= source_stop_ns
                     for row in sync["source"]["post_exchanges"]),
                 "source post-bank SYNC began before verified stop response")
    minimum_start_delay_ms = source_profile.get("minimum_tx_start_delay_after_bankstart_ms")
    expected_start_not_before = bankstart_ns + int(float(minimum_start_delay_ms) * 1_000_000)
    _require(control.get("tx_start_not_before_delay_ms") == minimum_start_delay_ms and
             control.get("tx_start_not_before_host_monotonic_ns") ==
                expected_start_not_before,
             "TX START not-before bound differs from BANKSTART plus the frozen 2 ms")
    if condition != "source-off":
        _verify_arm_before_receiver_go(control, host_timing)
    if condition == "source-off":
        _require(control.get("arm_command_sent") is False and
                 control.get("start_command_sent") is False,
                 "source-off control unexpectedly commanded ARM/START")
    else:
        _require(control.get("arm_verified") is True and
                 control.get("arm_command_sent") is True,
                 "prepared control did not verify its arm-only PHY state")
    if condition == "arm-only":
        stop = control.get("stop_fields", {})
        _require(control.get("start_command_sent") is False and
                 isinstance(stop, dict) and stop.get("previous_active") == "0",
                 "arm-only control unexpectedly started TX or stopped an active source")
    if condition == "bounded-active":
        trace = control.get("timing_trace", {})
        stop = control.get("stop_fields", {})
        _require(control.get("start_command_sent") is True and
                 control.get("pre_gate_start_ack") == EXPECTED_PRE_GATE_ACK and
                 control.get("gate_on_readback_response") == EXPECTED_GATE_ON_ACK and
                 control.get("gate_on_readback_acknowledged") is True and
                 control.get("source_started_after_receiver_bankstart") is True and
                 control.get("host_bankstart_to_gate_ack_gate") == "PASS" and
                 control.get("timing_trace_passed") is True and
                 isinstance(trace, dict) and trace.get("trace_integrity") == "PASS" and
                 trace.get("trace_completion") == "COMPLETE" and
                 trace.get("radio_off_result") == "PASS" and
                 trace.get("edge_brackets_available") is True and
                 isinstance(trace.get("epoch_us"), int) and
                 trace.get("edge_count") == 8 and
                 trace.get("max_lateness_us", MAX_TX_LATENESS_US + 1) <= MAX_TX_LATENESS_US and
                 isinstance(stop, dict) and stop.get("reason") == "pattern-complete" and
                 stop.get("previous_active") == "1",
                 "bounded-active source trace/stop gate failed")
        _verify_active_source_timing(control, duplex.get("capture", {}),
                                     trace, source_profile)


def _wire_serialization_us(line: str) -> int:
    byte_count = len(line.encode("ascii")) + 2
    return (byte_count * 10_000_000 + 115_200 - 1) // 115_200


def _verify_arm_before_receiver_go(control: dict[str, Any],
                                   capture_timing: dict[str, Any]) -> None:
    values = (
        capture_timing.get("bankready_line_received_monotonic_ns"),
        control.get("receiver_before_go_hook_start_monotonic_ns"),
        control.get("arm_command_write_start_monotonic_ns"),
        control.get("arm_command_write_complete_monotonic_ns"),
        control.get("arm_response_received_monotonic_ns"),
        capture_timing.get("before_go_hook_complete_monotonic_ns"),
        capture_timing.get("before_go_write_hook_start_monotonic_ns"),
        capture_timing.get("before_go_write_hook_complete_monotonic_ns"),
        capture_timing.get("go_write_start_monotonic_ns"),
        capture_timing.get("go_write_complete_monotonic_ns"),
        capture_timing.get("bankstart_line_received_monotonic_ns"),
    )
    _require(all(isinstance(value, int) and not isinstance(value, bool) and value > 0
                 for value in values) and
             tuple(values) == tuple(sorted(values)),
             "TX ARM acknowledgement did not complete before receiver BANK GO/BANKSTART")


def _verify_active_source_timing(control: dict[str, Any], capture: dict[str, Any],
                                 trace: dict[str, Any],
                                 source_profile: dict[str, Any]) -> None:
    pre_ack = str(source_profile["pre_gate_ack"]["wire_line_body"])
    gate_ack = str(source_profile["post_gate_readback_ack"]["wire_line_body"])
    pre_bytes = len(pre_ack.encode("ascii")) + 2
    gate_bytes = len(gate_ack.encode("ascii")) + 2
    bankstart_ns = control.get("receiver_bankstart_line_received_monotonic_ns")
    arm_ack_ns = control.get("arm_response_received_monotonic_ns")
    start_write_ns = control.get("start_command_write_start_monotonic_ns")
    pre_ack_ns = control.get("pre_gate_start_ack_received_monotonic_ns")
    gate_ack_ns = control.get("gate_on_readback_ack_received_monotonic_ns")
    values = (bankstart_ns, arm_ack_ns, start_write_ns, pre_ack_ns, gate_ack_ns)
    _require(all(isinstance(value, int) and not isinstance(value, bool) and value > 0
                 for value in values),
             "active source timing receipt is missing a host monotonic timestamp")
    assert isinstance(bankstart_ns, int) and isinstance(start_write_ns, int)
    assert isinstance(gate_ack_ns, int) and isinstance(pre_ack_ns, int)
    _require(arm_ack_ns <= start_write_ns <= pre_ack_ns <= gate_ack_ns and
             start_write_ns >= bankstart_ns + 2_000_000,
             "TX ARM/START did not follow the receiver BANKSTART plus fixed 2 ms delay")
    measured_ms = (gate_ack_ns - bankstart_ns) / 1_000_000.0
    recorded_ms = control.get("host_bankstart_to_gate_ack_ms")
    max_delay_ms = source_profile.get("max_bankstart_to_gate_ack_ms")
    _require(isinstance(recorded_ms, (int, float)) and not isinstance(recorded_ms, bool) and
             math.isfinite(recorded_ms) and abs(recorded_ms - measured_ms) <= 1e-9 and
             isinstance(max_delay_ms, (int, float)) and not isinstance(max_delay_ms, bool) and
             0.0 <= measured_ms <= max_delay_ms == 15.0 and
             control.get("host_bankstart_to_gate_ack_gate") == "PASS" and
             control.get("host_bankstart_to_gate_ack_scope") ==
                "host monotonic BANKSTART-receipt-to-gate-register-readback ACK; not an RF edge or shared sample clock",
             "active BANKSTART-to-gate ACK timing is outside its frozen host-only bound")
    _require(control.get("pre_gate_ack_wire_bytes") == pre_bytes and
             control.get("gate_on_ack_wire_bytes") == gate_bytes and
             control.get("start_ack_scope") ==
                "host received firmware confirmation of gate-register-on readback; not an RF edge or measured output",
             "active source ACK accounting differs from the frozen acknowledgement lines")
    capture_timing = capture.get("host_timing", {})
    _require(isinstance(capture_timing, dict) and
             capture_timing.get("bankstart_line_received_monotonic_ns") == bankstart_ns and
             isinstance(capture_timing.get("go_write_start_monotonic_ns"), int) and
             capture_timing["go_write_start_monotonic_ns"] <
                capture_timing.get("go_write_complete_monotonic_ns", 0) < bankstart_ns and
             isinstance(capture_timing.get("bankend_line_received_monotonic_ns"), int) and
             capture_timing["bankend_line_received_monotonic_ns"] <=
                 control.get("stop_response_received_monotonic_ns", 0),
             "receiver BANKSTART/BANKEND host timing is inconsistent with TX ordering")
    after_start_start_ns = capture_timing.get("after_start_hook_start_monotonic_ns")
    after_start_complete_ns = capture_timing.get("after_start_hook_complete_monotonic_ns")
    minimum_start_ns = control.get("tx_start_not_before_host_monotonic_ns")
    _require(isinstance(minimum_start_ns, int) and
             isinstance(after_start_start_ns, int) and
             isinstance(after_start_complete_ns, int) and
             bankstart_ns <= after_start_start_ns <= start_write_ns <=
                after_start_complete_ns and start_write_ns >= minimum_start_ns,
             "bounded TX START did not follow BANKSTART and the frozen 2 ms minimum delay")
    edges = trace.get("edges")
    errors = trace.get("schedule_errors_us")
    _require(isinstance(edges, list) and len(edges) == len(EXPECTED_GATE_OFFSETS_US) and
             isinstance(errors, list) and len(errors) == len(EXPECTED_GATE_OFFSETS_US) and
             trace.get("edge_brackets_available") is True and
             trace.get("epoch_us") is not None,
             "active TX trace lacks all eight bracketed CPU-time edges")
    recomputed_errors: list[int] = []
    previous_request = previous_readback = -1
    for index, (edge, expected_gate, expected_offset) in enumerate(
            zip(edges, EXPECTED_GATE_STATES, EXPECTED_GATE_OFFSETS_US)):
        request_offset = edge.get("request_offset_us") if isinstance(edge, dict) else None
        readback_offset = edge.get("readback_offset_us") if isinstance(edge, dict) else None
        _require(isinstance(edge, dict) and edge.get("gate_on") is expected_gate and
                 isinstance(request_offset, int) and isinstance(readback_offset, int) and
                 previous_request <= request_offset and
                 previous_readback <= request_offset <= readback_offset and
                 readback_offset >= expected_offset,
                 f"active TX edge bracket is invalid at edge {index}")
        previous_request, previous_readback = request_offset, readback_offset
        error = readback_offset - expected_offset
        _require(error <= MAX_TX_LATENESS_US,
                 f"active TX edge {index} exceeds the fixed lateness bound")
        recomputed_errors.append(error)
    _require(errors == recomputed_errors and
             trace.get("max_lateness_us") == max(recomputed_errors) and
             trace.get("clock") == source_profile.get("gate_trace_clock") and
             trace.get("expected_edge_count") == len(EXPECTED_GATE_OFFSETS_US) and
             trace.get("overflow") is False,
             "active TX trace timing summary differs from the frozen profile")
    stop_received = control.get("stop_response_received_monotonic_ns")
    trace_received = control.get("timing_trace_received_monotonic_ns")
    bankend_received = capture_timing.get("bankend_line_received_monotonic_ns")
    _require(all(isinstance(value, int) and not isinstance(value, bool) and value > 0
                 for value in (stop_received, trace_received, bankend_received)) and
             bankend_received <= stop_received <= trace_received,
             "active TX stop/trace host timing does not follow the completed bank")


def _load_capture(run_dir: Path, row: dict[str, Any], plan: dict[str, Any],
                  run_record: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    payload_path = _child_path(run_dir, run_record.get("payload_file"), "payload file")
    duplex_path = _child_path(run_dir, run_record.get("duplex_file"), "duplex receipt")
    metadata_path = payload_path.with_suffix(".metadata.bin")
    bank_path = payload_path.with_suffix(".bank.json")
    _require(metadata_path.is_file() and bank_path.is_file(),
             f"bank {run_record.get('bank_index')} is missing metadata or bank sidecar")
    paths = {"payload": payload_path, "metadata": metadata_path,
             "bank": bank_path, "duplex": duplex_path}
    hashes = run_record.get("artifact_sha256")
    _require(isinstance(hashes, dict) and set(hashes) == set(paths),
             "run bank artifact hash map is incomplete")
    artifacts: dict[str, bytes] = {}
    for name, path in paths.items():
        data = path.read_bytes()
        _require(isinstance(hashes.get(name), str) and
                 hashes[name].upper() == _sha256(data),
                 f"bank {run_record.get('bank_index')} {name} SHA-256 differs from run receipt")
        artifacts[name] = data
    payload = artifacts["payload"]
    metadata = artifacts["metadata"]
    bank = _read_json(bank_path, "bank sidecar")
    duplex = _read_json(duplex_path, "duplex receipt")
    receiver = str(expected["receiver"])
    condition = str(expected["condition"])
    receiver_identity = str(plan["boards"][receiver]["usb_identity_sha256"]).upper()
    source_identity = str(plan["boards"]["B"]["usb_identity_sha256"]).upper()
    receiver_profile = plan.get("receiver_profile_during_run", {})
    source_profile = plan.get("source_profile_during_run", {})
    decoded_rows = _verify_bank(
        payload, metadata, bank,
        receiver_version=str(receiver_profile.get("version", "")))
    _verify_duplex(duplex, receiver=receiver, condition=condition,
                   receiver_identity=receiver_identity, source_identity=source_identity,
                   receiver_firmware=str(receiver_profile.get("firmware", "")),
                   receiver_version=str(receiver_profile.get("version", "")),
                   source_firmware=str(source_profile.get("firmware", "")),
                   source_version=str(source_profile.get("version", "")),
                   source_profile=source_profile)
    q_values = q64_rows(payload)
    _require(len(q_values) == len(decoded_rows), "q64 row count differs from binary metadata")
    return {
        "bank_index": run_record["bank_index"],
        "receiver": receiver,
        "condition": condition,
        "block": expected.get("block", expected.get("replicate")),
        "nonce": bank.get("nonce"),
        "payload_sha256": hashes["payload"].upper(),
        "metadata_sha256": hashes["metadata"].upper(),
        "duplex_sha256": hashes["duplex"].upper(),
        "row_start_us_receiver_local": [row["start_us"] for row in decoded_rows],
        "row_capture_end_us_receiver_local": [row["capture_end_us"] for row in decoded_rows],
        "row_metadata": decoded_rows,
        "row_q64": list(q_values),
        "q64_median": statistics.median(q_values),
        "q64_min": min(q_values),
        "q64_max": max(q_values),
        "tx_gate_trace_tx_local": duplex.get("source_control", {}).get("timing_trace"),
        "tx_start_command_write_host_monotonic_ns": duplex.get("source_control", {}).get(
            "start_command_write_start_monotonic_ns"),
        "bank_epoch_us_receiver_local": bank["end"]["epoch_us"],
        "bankstart_host_monotonic_ns": duplex.get("source_control", {}).get(
            "receiver_bankstart_line_received_monotonic_ns"),
        "tx_start_not_before_host_monotonic_ns": duplex.get("source_control", {}).get(
            "tx_start_not_before_host_monotonic_ns"),
        "clock_sync": duplex.get("clock_sync"),
        "timing_alignment_scope": (
            "firmware capture-transaction intervals mapped to host monotonic time; "
            "no RF/sample aperture or RF-edge measurement"),
    }


def _fit_bank_clock_maps(bank: dict[str, Any]) -> dict[str, DeviceClockMap]:
    sync = bank.get("clock_sync")
    _require(isinstance(sync, dict) and sync.get("quality_gate") == "PASS",
             f"bank {bank.get('bank_index')} has no passing clock-sync receipt")
    maps: dict[str, DeviceClockMap] = {}
    for name in ("source", "receiver"):
        item = sync.get(name, {})
        pre = item.get("pre_exchanges") if isinstance(item, dict) else None
        post = item.get("post_exchanges") if isinstance(item, dict) else None
        _require(isinstance(pre, list) and len(pre) >= 2 and
                 isinstance(post, list) and len(post) >= 2,
                 f"bank {bank.get('bank_index')} {name} SYNC does not bracket the bank")
        mapper = DeviceClockMap.fit([*pre, *post])
        reported = item.get("fit", {})
        _require(isinstance(reported, dict) and
                 reported.get("exchange_count") == len(pre) + len(post) and
                 reported.get("uncertainty_ns") == mapper.uncertainty_ns and
                 reported.get("slope_ns_per_microsecond") ==
                    mapper.slope_ns_per_microsecond and
                 reported.get("intercept_ns") == mapper.intercept_ns,
                 f"bank {bank.get('bank_index')} {name} clock fit differs from raw SYNC")
        _require(mapper.uncertainty_ns <= 1_250_000,
                 f"bank {bank.get('bank_index')} {name} clock envelope exceeds 1.25 ms")
        maps[name] = mapper
    combined = maps["source"].uncertainty_ns + maps["receiver"].uncertainty_ns
    _require(combined <= 2_500_000 and
             sync.get("combined_active_uncertainty_ns") == combined,
             f"bank {bank.get('bank_index')} combined clock envelope exceeds 2.5 ms")
    return maps


def _edge_transition(mapper: DeviceClockMap, epoch_us: int,
                     edge: dict[str, Any]) -> MappedTimestamp:
    request_offset = edge.get("request_offset_us")
    readback_offset = edge.get("readback_offset_us")
    _require(isinstance(request_offset, int) and not isinstance(request_offset, bool) and
             isinstance(readback_offset, int) and not isinstance(readback_offset, bool) and
             0 <= request_offset <= readback_offset < 1_000_000,
             "gate edge does not contain a valid pre-write/readback bracket")
    request_raw = (epoch_us + request_offset) & 0xFFFFFFFF
    readback_raw = (epoch_us + readback_offset) & 0xFFFFFFFF
    request = mapper.map_timestamp(request_raw)
    readback = mapper.map_timestamp(readback_raw)
    _require(readback.host_monotonic_ns >= request.host_monotonic_ns,
             "mapped gate edge bracket is reversed")
    midpoint = (request.host_monotonic_ns + readback.host_monotonic_ns) / 2.0
    half_bracket = math.ceil(
        (readback.host_monotonic_ns - request.host_monotonic_ns) / 2.0)
    return MappedTimestamp(
        device_micros=request_raw,
        unwrapped_device_micros=request.unwrapped_device_micros,
        host_monotonic_ns=midpoint,
        uncertainty_ns=mapper.uncertainty_ns + half_bracket,
    )


def _gate_windows(mapper: DeviceClockMap,
                  trace: dict[str, Any]) -> tuple[list[MappedDeviceInterval],
                                                 list[MappedDeviceInterval]]:
    epoch = trace.get("epoch_us")
    edges = trace.get("edges")
    _require(isinstance(epoch, int) and not isinstance(epoch, bool) and
             0 <= epoch <= 0xFFFFFFFF and isinstance(edges, list) and len(edges) == 8 and
             trace.get("edge_brackets_available") is True,
             "TX trace does not expose a complete absolute epoch and edge brackets")
    on_windows: list[MappedDeviceInterval] = []
    gap_windows: list[MappedDeviceInterval] = []
    transitions: list[MappedTimestamp] = []
    previous_readback_offset = -1
    for index, edge in enumerate(edges):
        _require(isinstance(edge, dict) and edge.get("gate_on") is EXPECTED_GATE_STATES[index],
                 f"TX trace gate state differs at edge {index}")
        request_offset = edge.get("request_offset_us")
        readback_offset = edge.get("readback_offset_us")
        _require(isinstance(request_offset, int) and not isinstance(request_offset, bool) and
                 isinstance(readback_offset, int) and not isinstance(readback_offset, bool) and
                 previous_readback_offset <= request_offset <= readback_offset,
                 f"TX trace edge {index} overlaps or reverses a prior write/readback bracket")
        transitions.append(_edge_transition(mapper, epoch, edge))
        previous_readback_offset = readback_offset
    for index in (0, 2, 4, 6):
        start, end = transitions[index], transitions[index + 1]
        _require(end.host_monotonic_ns > start.host_monotonic_ns,
                 f"TX active gate window {index // 2} is empty or reversed")
        on_windows.append(MappedDeviceInterval(start=start, end=end))
    for index in (1, 3, 5):
        start, end = transitions[index], transitions[index + 1]
        _require(end.host_monotonic_ns > start.host_monotonic_ns,
                 f"TX inter-pulse gap {index // 2} is empty or reversed")
        gap_windows.append(MappedDeviceInterval(start=start, end=end))
    return on_windows, gap_windows


def _shift_gate_template(windows: list[MappedDeviceInterval], *,
                         source_anchor_ns: int,
                         target_anchor_ns: int) -> list[MappedDeviceInterval]:
    shifted = []
    for window in windows:
        start = MappedTimestamp(
            device_micros=0, unwrapped_device_micros=0,
            host_monotonic_ns=(target_anchor_ns +
                               window.start.host_monotonic_ns - source_anchor_ns),
            uncertainty_ns=window.start.uncertainty_ns,
        )
        end = MappedTimestamp(
            device_micros=0, unwrapped_device_micros=0,
            host_monotonic_ns=(target_anchor_ns +
                               window.end.host_monotonic_ns - source_anchor_ns),
            uncertainty_ns=window.end.uncertainty_ns,
        )
        shifted.append(MappedDeviceInterval(start=start, end=end))
    return shifted


def _classify_bank_rows(bank: dict[str, Any], receiver_clock: DeviceClockMap,
                        on_windows: list[MappedDeviceInterval],
                        gap_windows: list[MappedDeviceInterval], *,
                        label_source: str) -> dict[str, Any]:
    epoch = bank.get("bank_epoch_us_receiver_local")
    rows = bank.get("row_metadata")
    q_values = bank.get("row_q64")
    _require(isinstance(epoch, int) and not isinstance(epoch, bool) and
             isinstance(rows, list) and len(rows) == ROWS and
             isinstance(q_values, list) and len(q_values) == ROWS,
             f"bank {bank.get('bank_index')} is missing receiver epoch/row values")
    classified: list[dict[str, Any]] = []
    on_counts = [0] * 4
    gap_counts = [0] * 3
    for index, (row, q_value) in enumerate(zip(rows, q_values)):
        start_raw = (epoch + int(row["start_us"])) & 0xFFFFFFFF
        end_raw = (epoch + int(row["capture_end_us"])) & 0xFFFFFFFF
        interval = receiver_clock.map_interval(start_raw, end_raw)
        on_states = [classify_mapped_interval(interval, [window])
                     for window in on_windows]
        gap_states = [classify_mapped_interval(interval, [window])
                      for window in gap_windows]
        if "definitely-on" in on_states:
            state = "inside-observed-on-envelope"
            event_index = on_states.index("definitely-on")
            on_counts[event_index] += 1
        elif "definitely-on" in gap_states:
            state = "inside-observed-gap-envelope"
            event_index = gap_states.index("definitely-on")
            gap_counts[event_index] += 1
        elif "ambiguous" in on_states or "ambiguous" in gap_states:
            state = "ambiguous"
            event_index = None
        else:
            state = "outside-pattern"
            event_index = None
        classified.append({
            "row": index,
            "q64": q_value,
            "class": state,
            "event_index": event_index,
            "capture_start_host_monotonic_ns": interval.start.host_monotonic_ns,
            "capture_end_host_monotonic_ns": interval.end.host_monotonic_ns,
            "receiver_clock_empirical_uncertainty_ns": receiver_clock.uncertainty_ns,
        })
    on_values = [row["q64"] for row in classified
                 if row["class"] == "inside-observed-on-envelope"]
    gap_values = [row["q64"] for row in classified
                  if row["class"] == "inside-observed-gap-envelope"]
    coverage = {
        "inside_observed_on_envelope_rows": len(on_values),
        "inside_observed_gap_envelope_rows": len(gap_values),
        "ambiguous_rows": sum(row["class"] == "ambiguous" for row in classified),
        "outside_pattern_rows": sum(row["class"] == "outside-pattern" for row in classified),
        "rows_inside_observed_envelope_by_on_pulse": on_counts,
        "rows_inside_observed_envelope_by_in_train_gap": gap_counts,
    }
    coverage["pass"] = (
        coverage["inside_observed_on_envelope_rows"] >= 4 and
        coverage["inside_observed_gap_envelope_rows"] >= 4 and
        all(count >= 1 for count in on_counts) and
        all(count >= 1 for count in gap_counts))
    bank["row_classification"] = classified
    bank["gate_template_source"] = label_source
    bank["timing_coverage"] = coverage
    bank["q64_inside_observed_on_envelope_median"] = (
        statistics.median(on_values) if on_values else None)
    bank["q64_inside_observed_gap_envelope_median"] = (
        statistics.median(gap_values) if gap_values else None)
    bank["q64_on_minus_gap"] = (
        bank["q64_inside_observed_on_envelope_median"] -
        bank["q64_inside_observed_gap_envelope_median"]
        if on_values and gap_values else None)
    return bank


def _verify_restoration(restoration: dict[str, Any], plan: dict[str, Any]) -> None:
    _require(restoration.get("result") == "PASS" and
             restoration.get("all_restored") is True and
             restoration.get("all_board_radio_off") is True,
             "restoration receipt does not pass image and all-board safe-off gates")
    restored = restoration.get("restored", {})
    final = restoration.get("final_safe_off", {})
    artifacts = plan.get("artifacts", {})
    _require(isinstance(restored, dict) and set(restored) == set("ABC") and
             isinstance(final, dict) and set(final) == set("ABC"),
             "restoration receipt is missing a board")
    for alias in "ABC":
        expected = artifacts.get(f"restore_{alias}", {})
        item = restored[alias]
        image = item.get("image", {})
        flash = item.get("flash", {})
        off = final[alias]
        off_status = off.get("status", {})
        _require(item.get("result") == "PASS" and
                 image.get("image_file") == expected.get("image_file") and
                 image.get("image_sha256", "").upper() ==
                 str(expected.get("image_sha256", "")).upper() and
                 image.get("image_bytes") == expected.get("image_bytes"),
                 f"Board {alias} restored image differs from the frozen plan")
        _verify_flash_record(flash, expected, f"Board {alias} exact restore")
        _require(off.get("result") == "PASS" and
                 off_status.get("radio_off_verified") is True and
                 off_status.get("firmware", {}).get("radio") == "off",
                 f"Board {alias} final restored firmware is not verified radio-off")


def _verify_flash_record(flash: dict[str, Any], expected: dict[str, Any], label: str) -> None:
    readback = flash.get("readback", {})
    _require(flash.get("image_file") == expected.get("image_file") and
             flash.get("image_sha256", "").upper() ==
             str(expected.get("image_sha256", "")).upper() and
             flash.get("image_bytes") == expected.get("image_bytes") and
             flash.get("write_verify") == "PASS" and
             flash.get("readback_sha256_check") == "PASS" and
             readback.get("readback_sha256", "").upper() ==
             str(expected.get("image_sha256", "")).upper() and
             readback.get("readback_bytes") == expected.get("image_bytes"),
             f"{label} exact image/readback gate failed")


def _verify_installation(installation: dict[str, Any], plan: dict[str, Any]) -> None:
    _require(installation.get("result") == "PASS" and
             installation.get("flash_attempted_any") is True,
             "installation receipt does not pass after target flashing")
    boards = installation.get("boards", {})
    _require(isinstance(boards, dict) and set(boards) == set("ABC"),
             "installation receipt is missing a board")
    artifacts = plan.get("artifacts", {})
    for alias in "ABC":
        target_name = "source_target" if alias == "B" else "receiver_target"
        item = boards[alias]
        _require(item.get("result") == "PASS" and
                 item.get("target_artifact") == target_name,
                 f"Board {alias} target installation did not pass")
        _verify_flash_record(item.get("flash", {}), artifacts.get(target_name, {}),
                             f"Board {alias} target installation")
        target_info = item.get("target_info", {})
        if alias == "B":
            info = target_info.get("final_info", {})
            expected = plan.get("source_profile_during_run", {})
        else:
            info = target_info.get("final", {})
            expected = plan.get("receiver_profile_during_run", {})
        _require(target_info.get("radio_off_verified") is True and
                 info.get("firmware") == expected.get("firmware") and
                 info.get("version") == expected.get("version") and
                 info.get("radio") == "off",
                 f"Board {alias} target profile did not verify radio-off")


def _verify_implementation_hashes(plan: dict[str, Any]) -> dict[str, str]:
    expected = plan.get("implementation_file_sha256")
    _require(isinstance(expected, dict) and expected,
             "plan must pin the implementation files used by this experiment")
    verified: dict[str, str] = {}
    for relative, digest in expected.items():
        _require(isinstance(relative, str) and relative and
                 isinstance(digest, str) and len(digest) == 64,
                 "plan implementation source hash entry is malformed")
        source = (REPOSITORY_ROOT / relative).resolve()
        try:
            source.relative_to(REPOSITORY_ROOT)
        except ValueError as exc:
            raise ValueError("plan implementation source escapes the repository") from exc
        _require(source.is_file(), f"plan implementation source is missing: {relative}")
        actual = _sha256(source.read_bytes())
        _require(actual == digest.upper(),
                 f"plan implementation source changed after freeze: {relative}")
        verified[relative] = actual
    return verified


def analyze(plan_path: str | Path, run_path: str | Path) -> dict[str, Any]:
    """Validate a completed 24-bank run and compute its preregistered contrasts."""
    plan_path = Path(plan_path).resolve()
    run_path = Path(run_path).resolve()
    plan_bytes = plan_path.read_bytes()
    run_bytes = run_path.read_bytes()
    plan_hash = _sha256(plan_bytes)
    plan = _read_json(plan_path, "preregistration")
    run = _read_json(run_path, "run receipt")
    _require(plan.get("schema") == PLAN_SCHEMA and plan.get("result") == "NOT-RUN",
             "analysis requires the immutable NOT-RUN frozen plan")
    _verify_frozen_analysis_design(plan)
    implementation_hashes = _verify_implementation_hashes(plan)
    _require(run.get("schema") == RUN_SCHEMA and run.get("result") == "PASS",
             "analysis requires a complete 24-bank PASS run")
    _require(run.get("preregistration_sha256", "").upper() == plan_hash,
             "run receipt does not bind the exact frozen plan")
    _require(run.get("schedule") == plan.get("schedule"),
             "run schedule differs from the frozen plan")
    _require(run.get("all_restored") is True and
             run.get("all_restored_radios_off") is True and
             run.get("restoration_result") == "PASS",
             "run lacks exact restoration and final all-board safe-off gates")
    for alias in "ABC":
        status = run.get("closeout_safe_off", {}).get(alias, {})
        _require(status.get("radio_off_verified") is True,
                 f"Board {alias} final target safe-off was not verified")
    identities = {alias: plan.get("boards", {}).get(alias, {}).get("usb_identity_sha256", "").upper()
                  for alias in "ABC"}
    _require(all(len(value) == 64 for value in identities.values()) and
             len(set(identities.values())) == 3,
             "plan does not bind three distinct A/B/C USB identities")
    _require({alias: value.upper() for alias, value in
             run.get("usb_identity_sha256_by_alias", {}).items()} == identities,
             "run device identity map differs from the frozen plan")
    cells = _check_schedule(plan, run)

    run_dir = run_path.parent
    installation_path = _child_path(
        run_dir, run.get("installation_receipt"), "installation receipt")
    installation = _read_json(installation_path, "installation receipt")
    _verify_installation(installation, plan)
    restoration_path = _child_path(run_dir, run.get("restoration_receipt"), "restoration receipt")
    restoration = _read_json(restoration_path, "restoration receipt")
    _verify_restoration(restoration, plan)

    bank_rows: list[dict[str, Any]] = []
    for cell in sorted(cells, key=lambda item: int(cells[item]["bank_index"])):
        scheduled = cells[cell]
        run_record = next(row for row in run["banks"]
                          if row.get("bank_index") == scheduled.get("bank_index"))
        bank_rows.append(_load_capture(run_dir, scheduled, plan, run_record, scheduled))

    by_cell = {(item["receiver"], item["block"], item["condition"]): item
               for item in bank_rows}
    clocks_by_bank = {item["bank_index"]: _fit_bank_clock_maps(item)
                      for item in bank_rows}
    templates: dict[tuple[str, int], tuple[list[MappedDeviceInterval],
                                           list[MappedDeviceInterval], int]] = {}
    for receiver in ("A", "C"):
        for block in range(1, 5):
            active = by_cell[(receiver, block, "bounded-active")]
            trace = active.get("tx_gate_trace_tx_local")
            on_windows, gap_windows = _gate_windows(
                clocks_by_bank[active["bank_index"]]["source"], trace)
            anchor_ns = active.get("tx_start_command_write_host_monotonic_ns")
            active_bankstart_ns = active.get("bankstart_host_monotonic_ns")
            _require(isinstance(anchor_ns, int) and not isinstance(anchor_ns, bool) and
                     isinstance(active_bankstart_ns, int) and
                     not isinstance(active_bankstart_ns, bool) and
                     anchor_ns >= active_bankstart_ns + 2_000_000,
                     "active TX START request does not follow its frozen 2 ms minimum delay")
            active_delay_ns = anchor_ns - active_bankstart_ns
            _require(active_delay_ns <= 15_000_000,
                     "active TX START request exceeds the frozen 15 ms BANKSTART-to-gate-ACK limit")
            templates[(receiver, block)] = (on_windows, gap_windows, anchor_ns)

    for item in bank_rows:
        receiver, block, condition = item["receiver"], item["block"], item["condition"]
        on_template, gap_template, active_anchor = templates[(receiver, block)]
        if condition == "bounded-active":
            on_windows, gap_windows = on_template, gap_template
            template_source = "actual mapped TX gate-register write/readback edges"
        else:
            target_bankstart_ns = item.get("bankstart_host_monotonic_ns")
            _require(isinstance(target_bankstart_ns, int) and
                     not isinstance(target_bankstart_ns, bool),
                     "control bank lacks its BANKSTART host receipt")
            active_delay_ns = active_anchor - by_cell[(receiver, block, "bounded-active")][
                "bankstart_host_monotonic_ns"]
            target_anchor = target_bankstart_ns + active_delay_ns
            on_windows = _shift_gate_template(
                on_template, source_anchor_ns=active_anchor, target_anchor_ns=target_anchor)
            gap_windows = _shift_gate_template(
                gap_template, source_anchor_ns=active_anchor, target_anchor_ns=target_anchor)
            template_source = (
                "matched block active gate schedule shifted by its realized TX START command-write offset from BANKSTART")
        item["matched_template_anchor_host_monotonic_ns"] = (
            active_anchor if condition == "bounded-active" else target_anchor)
        item["matched_start_offset_from_bankstart_ns"] = (
            active_delay_ns if condition != "bounded-active" else
            active_anchor - by_cell[(receiver, block, "bounded-active")][
                "bankstart_host_monotonic_ns"])
        receiver_map = clocks_by_bank[item["bank_index"]]["receiver"]
        _classify_bank_rows(item, receiver_map, on_windows, gap_windows,
                            label_source=template_source)

    timing_coverage_passed = all(item["timing_coverage"]["pass"] for item in bank_rows)
    receiver_association: dict[str, Any] = {}
    association_passed_for_all_receivers = True
    for receiver in ("A", "C"):
        block_rows = []
        qualifying_blocks = 0
        for block in range(1, 5):
            active = by_cell[(receiver, block, "bounded-active")]
            source_off = by_cell[(receiver, block, "source-off")]
            arm_only = by_cell[(receiver, block, "arm-only")]
            active_delta = active["q64_on_minus_gap"]
            source_delta = source_off["q64_on_minus_gap"]
            arm_delta = arm_only["q64_on_minus_gap"]
            available = all(value is not None for value in
                            (active_delta, source_delta, arm_delta))
            active_positive = bool(available and active_delta > 0)
            active_exceeds_both = bool(
                available and active_delta > source_delta and active_delta > arm_delta)
            qualifies = active_positive and active_exceeds_both
            qualifying_blocks += int(qualifies)
            block_rows.append({
                "block": block,
                "active_on_minus_gap_q64": active_delta,
                "source_off_pseudo_on_minus_gap_q64": source_delta,
                "arm_only_pseudo_on_minus_gap_q64": arm_delta,
                "active_positive": active_positive,
                "active_exceeds_both_controls": active_exceeds_both,
                "block_qualifies": qualifies,
            })
        receiver_pass = timing_coverage_passed and qualifying_blocks >= 3
        association_passed_for_all_receivers &= receiver_pass
        receiver_association[receiver] = {
            "blocks": block_rows,
            "qualifying_blocks": qualifying_blocks,
            "required_blocks": 3,
            "block_count": 4,
            "screen_gate": "PASS" if receiver_pass else "INCONCLUSIVE",
        }
    if not timing_coverage_passed:
        scientific_disposition = "INCONCLUSIVE-TIMING-COVERAGE"
    elif association_passed_for_all_receivers:
        scientific_disposition = "DESCRIPTIVE-SOURCE-ASSOCIATED-ON-GAP-CODE-RESPONSE"
    else:
        scientific_disposition = "INCONCLUSIVE-SOURCE-ASSOCIATION"

    return {
        "schema": ANALYSIS_SCHEMA,
        "claim_class": "DERIVED-DESCRIPTIVE-ANALYSIS",
        "result": "PASS",
        "timing_classification_scope": (
            "inside/outside labels use the observed empirical software-clock envelopes under an affine-map assumption; "
            "they are not formal timing guarantees against unobserved path asymmetry or nonlinear drift, and do not "
            "identify a PHY sample aperture or RF edge"),
        "created_from_files": {
            "preregistration": plan_path.name,
            "preregistration_sha256": plan_hash,
            "run_receipt": run_path.name,
            "run_receipt_sha256": _sha256(run_bytes),
            "restoration_receipt_sha256": _sha256(restoration_path.read_bytes()),
            "implementation_file_sha256_verified": implementation_hashes,
        },
        "analysis_method": {
            "row_metric": "signed-10 q64 = sqrt(mean(I^2 + Q^2)) / 512 over each 64-word row",
            "observation_time": "whole firmware capture transaction from receiver micros start_us through capture_end_us; not the PHY sample aperture",
            "clock_alignment": "separate micros-to-host monotonic fits with at least two pre-bank and two post-bank SYNC exchanges per device",
            "clock_uncertainty": "empirical half non-device round-trip envelope plus maximum fit residual; not a formal bound on unobserved path asymmetry or nonlinear drift",
            "gate_edge_intervals": "each transmitter transition spans register-write start through register readback; software state only, not an RF edge",
            "row_labels": "inside-observed-on/gap-envelope only when the complete mapped capture transaction clears empirical clock-map and register-edge envelopes under an affine-map assumption; these are not formal timing guarantees; ambiguous and outside-pattern rows remain reported",
            "contrasts": "per-bank median q64 of rows inside the observed on envelope minus rows inside the observed gap envelope; controls use the matched active gate template shifted from active TX START write to each control's BANKSTART receipt plus the matched block's realized active TX START command-write offset",
            "replicate_unit": "one complete bank; 32 rows are nested observations, not independent replicates",
            "timing_coverage_gate": "post-run interpretation gate: each bank needs at least four rows inside each observed envelope; each active pulse and each in-train gap needs at least one row within its matching observed envelope",
            "source_association_gate": "each receiver needs at least three of four blocks with positive active on-gap q64 and a value greater than both matched control contrasts; descriptive screen, not a significance test",
            "limitations": "code-domain capture-transaction association only; no calibrated RF amplitude, sample aperture, RF edge, carrier, sample rate, generic demodulation, or compliance claim",
        },
        "timing_coverage_result": (
            "PASS" if timing_coverage_passed else "INCONCLUSIVE-TIMING-COVERAGE"),
        "source_association_screen": receiver_association,
        "bank_count": len(bank_rows),
        "banks": bank_rows,
        "scientific_disposition": scientific_disposition,
    }
