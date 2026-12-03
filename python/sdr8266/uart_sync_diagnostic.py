"""Analyze the radio-free UART SYNC response-length timing screen.

This measurement separates the fixed device service interval from host-visible
round-trip time. Its non-device remainder still includes UART airtime, USB and
driver delay, host scheduling, and path asymmetry; it is not a calibrated clock
or RF measurement.
"""

from __future__ import annotations

import math
import random
import statistics
import struct
from typing import Any

from .duplex_clock_alignment import DeviceClockMap


PLAN_SCHEMA = "sdr8266-uart-sync-diagnostic-preregistration/1"
RUN_SCHEMA = "sdr8266-uart-sync-diagnostic-run/1"
ANALYSIS_SCHEMA = "sdr8266-uart-sync-diagnostic-analysis/1"
BOARDS = ("A", "B", "C")
BAUDS = (115_200, 460_800)
REPLY_LENGTHS = (9, 41, 73)
BLOCKS = (1, 2, 3)
EXCHANGES_PER_CELL_BLOCK = 6
SLOPE_TOLERANCE_FRACTION = 0.20
MAX_DEVICE_UNCERTAINTY_NS = 1_250_000
MAX_COMBINED_UNCERTAINTY_NS = 2_500_000
EXPECTED_BAUD_ORDER = {
    "A": (115_200, 460_800),
    "B": (460_800, 115_200),
    "C": (115_200, 460_800),
}
EXPECTED_SCOPE = {
    "participants": ["A", "B", "C"],
    "source_alias": None,
    "source_commands": [],
    "capture_started": False,
    "target_tx_commands_sent": False,
    "rf_stimulus": False,
    "radio_free_firmware": True,
    "temporary_application_flash": True,
    "exact_application_restoration_required": True,
    "final_original_firmware_radio_off_required": True,
    "excluded_endpoints_opened": [],
    "ports_are_transient_locators": True,
}

EXPECTED_ANALYSIS_PLAN = {
    "command": "SYNC\\n; identical for every response length",
    "reply_lengths_bytes": list(REPLY_LENGTHS),
    "device_reply_prefix": "R + uint32_le command_receive_micros + uint32_le response_start_micros",
    "padding": "byte i is 0xA0 | ((i - 9) & 0x1F), for i >= 9",
    "replication": "three blocks; six exchanges per board/baud/length/block cell; cells are acquisition units, exchanges are nested measurements",
    "baud_order_by_board": {key: list(value) for key, value in EXPECTED_BAUD_ORDER.items()},
    "serialization_model": "10 serial bits per response byte (8N1); expected full non-device RTT slope is 10/baud seconds per byte",
    "serialization_slope_tolerance_fraction": SLOPE_TOLERANCE_FRACTION,
    "clock_map": "existing DeviceClockMap.fit, separately per board/baud/reply-length using all 18 exchanges",
    "diagnostic_clock_budget": "for 9-byte/460800 diagnostic maps, each A/B/C uncertainty <=1.25 ms and B+A and B+C combined uncertainties <=2.5 ms",
    "radio_scope": "serial-only target; no Wi-Fi, PHY, capture, ARM, TX, or RF stimulus",
    "interpretation": "results characterize only the serial diagnostic image and host-visible transport; a later source/RX experiment must map clocks in its own instrumented firmware session; no RF/sample clock or RF edge calibration",
}


def make_schedule(seed: int) -> list[dict[str, Any]]:
    """Generate three length-randomized blocks with counterbalanced baud order."""
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("schedule seed must be a nonnegative integer")
    rng = random.Random(seed)
    result: list[dict[str, Any]] = []
    for board in BOARDS:
        for baud_index, baud in enumerate(EXPECTED_BAUD_ORDER[board], 1):
            for block in BLOCKS:
                lengths = list(REPLY_LENGTHS)
                rng.shuffle(lengths)
                for reply_bytes in lengths:
                    result.append({
                        "schedule_index": len(result) + 1,
                        "board": board,
                        "session_index": baud_index,
                        "block": block,
                        "baud": baud,
                        "reply_bytes": reply_bytes,
                        "exchange_count": EXCHANGES_PER_CELL_BLOCK,
                    })
    return result


def expected_slope_ns_per_byte(baud: int) -> float:
    """Return the nominal 8N1 response serialization slope in ns/byte."""
    if baud not in BAUDS or isinstance(baud, bool):
        raise ValueError("baud must be 115200 or 460800")
    return 10_000_000_000.0 / baud


def _integer(value: Any, label: str, minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return value


def _reply_bytes(exchange: dict[str, Any], expected_length: int) -> bytes:
    text = exchange.get("reply_hex")
    if not isinstance(text, str):
        raise ValueError("SYNC exchange must contain its raw reply as hexadecimal")
    try:
        reply = bytes.fromhex(text)
    except ValueError as exc:
        raise ValueError("SYNC reply hex is malformed") from exc
    if len(reply) != expected_length:
        raise ValueError("SYNC reply length differs from the frozen cell")
    if reply[0:1] != b"R":
        raise ValueError("SYNC reply marker differs from the frozen protocol")
    expected_padding = bytes(
        0xA0 | ((index - 9) & 0x1F)
        for index in range(9, expected_length)
    )
    if reply[9:] != expected_padding:
        raise ValueError("SYNC reply padding differs from the frozen deterministic pattern")
    return reply


def _ordinary_least_squares_slope(xs: list[float], ys: list[float]) -> float:
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("slope requires at least two paired points")
    x_mean = math.fsum(xs) / len(xs)
    y_mean = math.fsum(ys) / len(ys)
    denominator = math.fsum((value - x_mean) ** 2 for value in xs)
    if denominator <= 0:
        raise ValueError("slope x values must span at least two distinct values")
    return math.fsum((x - x_mean) * (y - y_mean)
                     for x, y in zip(xs, ys)) / denominator


def _validate_plan(plan: dict[str, Any]) -> list[dict[str, Any]]:
    if plan.get("schema") != PLAN_SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("analysis requires the frozen NOT-RUN SYNC diagnostic plan")
    seed = plan.get("schedule_seed")
    expected = make_schedule(seed) if isinstance(seed, int) and not isinstance(seed, bool) else None
    if expected is None or plan.get("schedule") != expected:
        raise ValueError("plan schedule differs from the registered generator")
    if plan.get("analysis_plan") != EXPECTED_ANALYSIS_PLAN:
        raise ValueError("frozen thresholds or method differ from the analysis contract")
    if plan.get("scope") != EXPECTED_SCOPE:
        raise ValueError("frozen physical scope differs from the radio-free diagnostic")
    return expected


def analyze_run(plan: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    """Verify raw SYNC replies and return independent integrity, slope, and map gates."""
    schedule = _validate_plan(plan)
    if run.get("schema") != RUN_SCHEMA:
        raise ValueError("run schema differs from the SYNC diagnostic contract")
    if run.get("schedule") != schedule:
        raise ValueError("run schedule differs from the frozen plan")
    if run.get("target_tx_commands_sent") is not False or run.get("capture_started") is not False:
        raise ValueError("radio-free diagnostic run contains an RF/capture action")
    if run.get("schedule_result") != "PASS":
        return {
            "schema": ANALYSIS_SCHEMA,
            "result": "INCOMPLETE",
            "measurement_result": "INCOMPLETE",
            "restoration_gate": _restoration_gate(run),
            "integrity_gate": "INCONCLUSIVE",
            "serialization_model_gate": "NOT-RUN",
            "diagnostic_clock_map_gate": "NOT-RUN",
            "subsequent_source_screen_requires_own_session_clock_map": True,
            "source_association": "NOT-RUN",
            "scope": EXPECTED_ANALYSIS_PLAN["interpretation"],
        }

    cells = run.get("cells")
    if not isinstance(cells, list) or len(cells) != len(schedule):
        raise ValueError("complete run must contain exactly one record per scheduled cell")

    normalized: dict[tuple[str, int, int, int], list[dict[str, Any]]] = {}
    cell_records: list[dict[str, Any]] = []
    for expected_cell, observed_cell in zip(schedule, cells):
        if not isinstance(observed_cell, dict):
            raise ValueError("run cell must be an object")
        for key in ("schedule_index", "board", "session_index", "block", "baud",
                    "reply_bytes", "exchange_count"):
            if observed_cell.get(key) != expected_cell[key]:
                raise ValueError(f"run cell {expected_cell['schedule_index']} differs at {key}")
        if observed_cell.get("length_ack") != f"LEN {expected_cell['reply_bytes']}":
            raise ValueError("LEN acknowledgement does not match the frozen response length")
        rows = observed_cell.get("exchanges")
        if not isinstance(rows, list) or len(rows) != EXCHANGES_PER_CELL_BLOCK:
            raise ValueError("each scheduled cell must retain exactly six SYNC exchanges")
        parsed_rows: list[dict[str, Any]] = []
        for repeat_index, raw in enumerate(rows, 1):
            if not isinstance(raw, dict) or raw.get("repeat_index") != repeat_index:
                raise ValueError("SYNC exchange repeat indices must be 1..6 in order")
            if raw.get("command") != "SYNC\\n":
                raise ValueError("SYNC command differs from the fixed one-line request")
            host_send = _integer(raw.get("host_send_perf_counter_ns"), "host send")
            host_receive = _integer(raw.get("host_receive_perf_counter_ns"), "host receive")
            if host_receive <= host_send:
                raise ValueError("host SYNC receive timestamp must follow send")
            reply = _reply_bytes(raw, expected_cell["reply_bytes"])
            device_receive, device_send = struct.unpack("<II", reply[1:9])
            device_elapsed_us = (device_send - device_receive) & 0xFFFFFFFF
            host_elapsed_ns = host_receive - host_send
            non_device_rtt_ns = host_elapsed_ns - device_elapsed_us * 1_000
            if non_device_rtt_ns < 0:
                raise ValueError("device handler interval exceeds observed host round trip")
            normalized_row = {
                "repeat_index": repeat_index,
                "host_send_perf_counter_ns": host_send,
                "device_receive_micros": device_receive,
                "device_send_micros": device_send,
                "host_receive_perf_counter_ns": host_receive,
                "device_service_us": device_elapsed_us,
                "host_round_trip_ns": host_elapsed_ns,
                "non_device_round_trip_ns": non_device_rtt_ns,
                "reply_hex": reply.hex().upper(),
            }
            parsed_rows.append(normalized_row)
            normalized.setdefault((expected_cell["board"], expected_cell["baud"],
                                   expected_cell["reply_bytes"], expected_cell["block"]), []).append(
                                       normalized_row)
        cell_records.append({
            **expected_cell,
            "length_ack": observed_cell["length_ack"],
            "exchanges": parsed_rows,
            "median_non_device_round_trip_ns": statistics.median(
                item["non_device_round_trip_ns"] for item in parsed_rows),
        })

    # Build one clock map per board / baud / length from all three blocks.
    maps: dict[str, Any] = {}
    map_by_key: dict[tuple[str, int, int], int] = {}
    for board in BOARDS:
        for baud in BAUDS:
            for reply_length in REPLY_LENGTHS:
                rows = [row for cell in cell_records
                        if cell["board"] == board and cell["baud"] == baud and
                        cell["reply_bytes"] == reply_length
                        for row in cell["exchanges"]]
                if len(rows) != 18:
                    raise ValueError("each board/baud/length clock map needs 18 exchanges")
                rows.sort(key=lambda item: item["host_send_perf_counter_ns"])
                clock_map = DeviceClockMap.fit(rows)
                key = f"{board}/{baud}/{reply_length}"
                maps[key] = clock_map.report()
                map_by_key[(board, baud, reply_length)] = clock_map.uncertainty_ns

    # Compare the registered within-block median RTT slopes to 8N1 predictions.
    slopes: list[dict[str, Any]] = []
    for board in BOARDS:
        for baud in BAUDS:
            expected_slope = expected_slope_ns_per_byte(baud)
            for block in BLOCKS:
                medians = {
                    length: statistics.median(
                        row["non_device_round_trip_ns"]
                        for row in normalized[(board, baud, length, block)])
                    for length in REPLY_LENGTHS
                }
                slope = _ordinary_least_squares_slope(
                    [float(length) for length in REPLY_LENGTHS],
                    [float(medians[length]) for length in REPLY_LENGTHS],
                )
                fraction_error = (slope - expected_slope) / expected_slope
                monotonic = medians[9] < medians[41] < medians[73]
                passed = (monotonic and abs(fraction_error) <= SLOPE_TOLERANCE_FRACTION)
                slopes.append({
                    "board": board,
                    "baud": baud,
                    "block": block,
                    "median_non_device_round_trip_ns_by_length": {
                        str(length): medians[length] for length in REPLY_LENGTHS},
                    "observed_slope_ns_per_byte": slope,
                    "expected_8n1_slope_ns_per_byte": expected_slope,
                    "fractional_error": fraction_error,
                    "monotonic_length_response": monotonic,
                    "result": "PASS" if passed else "FAIL",
                })
    serialization_gate = "PASS" if all(item["result"] == "PASS" for item in slopes) else "FAIL"

    # This is a budget check within the diagnostic image, not a map that can be
    # carried across a reset into another source/RX firmware session.
    nine_byte_maps = {board: map_by_key[(board, 460_800, 9)] for board in BOARDS}
    combined = {
        "B+A": nine_byte_maps["B"] + nine_byte_maps["A"],
        "B+C": nine_byte_maps["B"] + nine_byte_maps["C"],
    }
    device_pass = all(value <= MAX_DEVICE_UNCERTAINTY_NS
                      for value in nine_byte_maps.values())
    combined_pass = all(value <= MAX_COMBINED_UNCERTAINTY_NS
                        for value in combined.values())
    clock_gate = "PASS" if device_pass and combined_pass else "NO-GO"

    restoration_gate = _restoration_gate(run)
    overall_result = (
        "PASS" if restoration_gate == "PASS" else
        "FAIL_RESTORATION" if restoration_gate == "FAIL" else
        "NOT-VERIFIED_RESTORATION")
    return {
        "schema": ANALYSIS_SCHEMA,
        "result": overall_result,
        "measurement_result": "PASS",
        "restoration_result": run.get("restoration_result", "NOT-RECORDED"),
        "restoration_gate": restoration_gate,
        "integrity_gate": "PASS",
        "serialization_model_gate": serialization_gate,
        "diagnostic_clock_map_gate": clock_gate,
        "transport_budget_met_in_diagnostic_image": clock_gate == "PASS",
        "subsequent_source_screen_requires_own_session_clock_map": True,
        "source_association": "NOT-RUN",
        "cells": cell_records,
        "clock_maps": maps,
        "serialization_slopes": slopes,
        "prospective_460800_nine_byte_gate": {
            "max_device_uncertainty_ns": MAX_DEVICE_UNCERTAINTY_NS,
            "device_uncertainty_ns": nine_byte_maps,
            "per_device_result": "PASS" if device_pass else "FAIL",
            "max_combined_uncertainty_ns": MAX_COMBINED_UNCERTAINTY_NS,
            "combined_uncertainty_ns": combined,
            "combined_result": "PASS" if combined_pass else "FAIL",
        },
        "scope": EXPECTED_ANALYSIS_PLAN["interpretation"],
        "non_device_rtt_components": [
            "UART request/response airtime", "USB and driver delay",
            "host scheduling", "path asymmetry"],
    }


def _restoration_gate(run: dict[str, Any]) -> str:
    result = run.get("restoration_result")
    if result == "PASS":
        return "PASS"
    if result in {"FAIL", "FAIL_RECEIPT"}:
        return "FAIL"
    return "NOT-VERIFIED"
