#!/usr/bin/env python3
"""Analyze a completed preregistered COM16 IQS / COM24 bounded-TX pilot."""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import statistics
import struct
import zlib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


IQS_HEADER = struct.Struct("<4sIQHBBHBB")
IQS_CRC = struct.Struct("<I")
OUTPUT_SAMPLE_RATE_HZ = 125_000
NS_PER_SECOND = 1_000_000_000
NS_PER_MS = 1_000_000
EXPECTED_SAFEINFO = (
    "SAFEINFO radio=off wifi_initialized=0 wifi_started=0 rx_ready=0 "
    "nvs=driver-disabled rx=operator-command tx=not-exposed max_rx_ms=5000"
)


class AnalysisError(ValueError):
    """The pilot evidence does not satisfy the preregistered analysis input contract."""


@dataclass(frozen=True)
class FrameMetric:
    sequence: int
    sample_index: int
    count: int
    host_complete_ns: int
    duration_ns: int
    mean_i_code: float
    mean_q_code: float
    mean_power_code2: float


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def parse_iqs_frames(raw: bytes, metadata: list[dict[str, Any]]) -> list[FrameMetric]:
    """Decode interleaved signed 8-bit I,Q pairs and independently verify IQS CRCs."""
    frames: list[FrameMetric] = []
    offset = 0
    previous_sequence: int | None = None
    previous_sample_end: int | None = None
    for frame_number, record in enumerate(metadata):
        if offset + IQS_HEADER.size > len(raw):
            raise AnalysisError(f"truncated IQS header at frame {frame_number}")
        header = raw[offset : offset + IQS_HEADER.size]
        magic, sequence, sample_index, count, bits, flags, decimation, gain, shift = IQS_HEADER.unpack(header)
        if magic != b"IQS1" or count <= 0 or bits != 8:
            raise AnalysisError(f"unsupported IQS frame {frame_number}: magic={magic!r}, count={count}, bits={bits}")
        if flags != 0 or decimation != 128 or shift != 7:
            raise AnalysisError(f"IQS configuration/flags changed in frame {frame_number}")
        expected_fields = {
            "sequence": sequence,
            "sample_index": sample_index,
            "count": count,
            "bits": bits,
            "flags": flags,
            "decimation": decimation,
            "gain": gain,
            "shift": shift,
        }
        for key, value in expected_fields.items():
            if record.get(key) != value:
                raise AnalysisError(f"receipt/raw mismatch in frame {frame_number} field {key}")
        if record.get("valid") is not True or record.get("issues"):
            raise AnalysisError(f"capture receipt marks frame {frame_number} invalid")
        if previous_sequence is not None and sequence != ((previous_sequence + 1) & 0xFFFFFFFF):
            raise AnalysisError(f"sequence discontinuity at frame {frame_number}")
        if previous_sample_end is not None and sample_index != previous_sample_end:
            raise AnalysisError(f"sample-index discontinuity at frame {frame_number}")

        payload_size = count * 2
        payload_start = offset + IQS_HEADER.size
        payload_end = payload_start + payload_size
        crc_end = payload_end + IQS_CRC.size
        if crc_end > len(raw):
            raise AnalysisError(f"truncated IQS payload at frame {frame_number}")
        payload = raw[payload_start:payload_end]
        expected_crc = IQS_CRC.unpack(raw[payload_end:crc_end])[0]
        actual_crc = zlib.crc32(header + payload) & 0xFFFFFFFF
        if actual_crc != expected_crc or record.get("crc32_actual") != f"{actual_crc:08X}":
            raise AnalysisError(f"CRC mismatch at frame {frame_number}")

        signed = memoryview(payload).cast("b")
        i_values = signed[0::2]
        q_values = signed[1::2]
        sum_i = sum(i_values)
        sum_q = sum(q_values)
        sum_power = sum(value * value for value in signed)
        duration_ns = count * (NS_PER_SECOND // OUTPUT_SAMPLE_RATE_HZ)
        frames.append(
            FrameMetric(
                sequence=sequence,
                sample_index=sample_index,
                count=count,
                host_complete_ns=int(record["host_complete_ns"]),
                duration_ns=duration_ns,
                mean_i_code=sum_i / count,
                mean_q_code=sum_q / count,
                mean_power_code2=sum_power / count,
            )
        )
        offset = crc_end
        previous_sequence = sequence
        previous_sample_end = sample_index + count

    if offset != len(raw):
        raise AnalysisError(f"unparsed trailing IQS data: {len(raw) - offset} bytes")
    return frames


def host_receipt_timing_audit(frames: list[FrameMetric]) -> dict[str, Any]:
    """Check whether host frame-completion times can act as a sample-time axis.

    Under the registered constant-lag model, each frame occupies its nominal
    sample duration immediately before its host-completion timestamp. Adjacent
    sample intervals therefore cannot overlap. A shorter receipt gap proves
    that USB/host delivery was bursty enough to invalidate that model.
    """
    gaps_ns = [
        current.host_complete_ns - previous.host_complete_ns
        for previous, current in zip(frames, frames[1:])
    ]
    required_ns = [current.duration_ns for current in frames[1:]]
    overlap_count = sum(gap < duration for gap, duration in zip(gaps_ns, required_ns))
    return {
        "adjacent_frame_pairs": len(gaps_ns),
        "shorter_than_next_nominal_frame_count": overlap_count,
        "host_receipt_axis_physically_consistent": bool(gaps_ns) and overlap_count == 0,
        "interpretation": (
            "Adjacent host receipt gaps must be at least the next frame's nominal sample duration "
            "for a shared-lag host-time model; otherwise inferred sample intervals overlap."
        ),
    }


def event_interval(event: dict[str, Any]) -> tuple[int, int, str]:
    """Return the preregistered host-time interval for one 30 ms condition window."""
    if event.get("condition") == "OFF":
        start_ns = int(event["window_start_ns"])
        end_ns = int(event["window_end_ns"])
        if end_ns - start_ns != int(event["window_ms"] * NS_PER_MS):
            raise AnalysisError("OFF window duration differs from its recorded interval")
        return start_ns, end_ns, "recorded_OFF_window_start_end"
    if event.get("condition") == "ON":
        start_ns = int(event["start"]["ack_ns"])
        pulse_ms = int(event["pulse_ms"])
        if pulse_ms != 30 or int(event["start"]["ack"]["pulse_ms"]) != pulse_ms:
            raise AnalysisError("ON pulse differs from the preregistered 30 ms duration")
        return start_ns, start_ns + pulse_ms * NS_PER_MS, "TX_STARTING_ACK_receipt_plus_30ms"
    raise AnalysisError(f"unknown source condition: {event.get('condition')!r}")


def balanced_orders(pair_count: int, on_off_count: int) -> list[tuple[tuple[str, str], ...]]:
    """Enumerate the registered balanced OFF_ON/ON_OFF order assignments."""
    if not 0 <= on_off_count <= pair_count:
        raise ValueError("invalid balanced assignment dimensions")
    return [
        tuple(("ON", "OFF") if index in on_off_positions else ("OFF", "ON") for index in range(pair_count))
        for on_off_positions in itertools.combinations(range(pair_count), on_off_count)
    ]


def pair_deltas(
    windows: list[tuple[dict[str, Any], dict[str, Any]]],
    order: tuple[tuple[str, str], ...],
) -> list[float]:
    """Compute paired median-frame-power ratios after assigning period labels."""
    deltas: list[float] = []
    for pair_index, (first, second) in enumerate(windows):
        position_by_condition = {order[pair_index][0]: first, order[pair_index][1]: second}
        off_power = float(position_by_condition["OFF"]["median_frame_power_code2"])
        on_power = float(position_by_condition["ON"]["median_frame_power_code2"])
        if off_power <= 0 or on_power <= 0:
            raise AnalysisError("median native-code power must be positive for a dB ratio")
        deltas.append(10.0 * math.log10(on_power / off_power))
    return deltas


def exact_randomization_search(
    windows_by_lag: dict[int, list[tuple[dict[str, Any], dict[str, Any]]]],
    lag_grid_ns: list[int],
    observed_order: tuple[tuple[str, str], ...],
    *,
    minimum_frames: int,
    on_off_count: int,
) -> dict[str, Any]:
    """Search each balanced assignment over one common lag grid and compute max-statistic p."""
    assignments = balanced_orders(len(observed_order), on_off_count)
    if observed_order not in assignments:
        raise AnalysisError("observed seeded pair order is not in the registered balanced randomization set")
    eligible_lags = [
        lag for lag in lag_grid_ns
        if lag in windows_by_lag
        and all(first["frame_count"] >= minimum_frames and second["frame_count"] >= minimum_frames
                for first, second in windows_by_lag[lag])
    ]
    if not eligible_lags:
        return {
            "assignments": assignments,
            "eligible_lags_ns": [],
            "eligible_lag_count": 0,
            "lag_grid_complete": False,
            "observed_maximum_mean_delta_db": None,
            "observed_best_lags_ms": [],
            "selected_lag_ms": None,
            "selected_pair_deltas_db": [],
            "selected_mean_delta_db": None,
            "lag_adjusted_exact_p": None,
            "permutation_maxima": [],
            "observed_mean_by_lag": [],
        }

    scores: dict[tuple[tuple[str, str], ...], list[tuple[int, float, list[float]]]] = {}
    maxima: list[dict[str, Any]] = []
    for assignment in assignments:
        rows: list[tuple[int, float, list[float]]] = []
        for lag in eligible_lags:
            deltas = pair_deltas(windows_by_lag[lag], assignment)
            rows.append((lag, statistics.mean(deltas), deltas))
        scores[assignment] = rows
        maximum = max(row[1] for row in rows)
        best_lags = [row[0] for row in rows if math.isclose(row[1], maximum, rel_tol=0.0, abs_tol=1e-12)]
        maxima.append({
            "pair_order": [list(order) for order in assignment],
            "on_off_pair_positions_zero_based": [i for i, order in enumerate(assignment) if order == ("ON", "OFF")],
            "maximum_mean_delta_db": maximum,
            "best_lag_ms": [lag / NS_PER_MS for lag in best_lags],
            "eligible_lag_count": len(rows),
        })

    observed_rows = scores[observed_order]
    observed_maximum = max(row[1] for row in observed_rows)
    best_lags = [row[0] for row in observed_rows if math.isclose(row[1], observed_maximum, rel_tol=0.0, abs_tol=1e-12)]
    tolerance = 1e-12
    p_value = sum(item["maximum_mean_delta_db"] >= observed_maximum - tolerance for item in maxima) / len(maxima)
    selected_lag = min(best_lags)
    selected_row = next(row for row in observed_rows if row[0] == selected_lag)
    grid_complete = eligible_lags == lag_grid_ns
    return {
        "assignments": assignments,
        "eligible_lags_ns": eligible_lags,
        "eligible_lag_count": len(eligible_lags),
        "lag_grid_complete": grid_complete,
        "observed_maximum_mean_delta_db": observed_maximum,
        "observed_best_lags_ms": [lag / NS_PER_MS for lag in best_lags],
        "selected_lag_ms": selected_lag / NS_PER_MS,
        "selected_pair_deltas_db": selected_row[2],
        "selected_mean_delta_db": selected_row[1],
        "lag_adjusted_exact_p": p_value if grid_complete else None,
        "permutation_maxima": maxima,
        "observed_mean_by_lag": [
            {"lag_ms": lag / NS_PER_MS, "mean_delta_db": mean_delta, "pair_deltas_db": deltas}
            for lag, mean_delta, deltas in observed_rows
        ],
    }


def frame_window_stats(frames: list[FrameMetric], start_ns: int, end_ns: int, lag_ns: int) -> dict[str, Any]:
    selected: list[FrameMetric] = []
    for frame in frames:
        sample_end_ns = frame.host_complete_ns - lag_ns
        sample_start_ns = sample_end_ns - frame.duration_ns
        if sample_start_ns >= start_ns and sample_end_ns <= end_ns:
            selected.append(frame)
    if not selected:
        return {"frame_count": 0, "frame_sequences": [], "median_frame_power_code2": None}
    return {
        "frame_count": len(selected),
        "frame_sequences": [frame.sequence for frame in selected],
        "sample_indices": [frame.sample_index for frame in selected],
        "median_frame_power_code2": statistics.median(frame.mean_power_code2 for frame in selected),
        "mean_frame_power_code2": statistics.mean(frame.mean_power_code2 for frame in selected),
        "frame_mean_i_codes": [frame.mean_i_code for frame in selected],
        "frame_mean_q_codes": [frame.mean_q_code for frame in selected],
    }


def validate_on_event(event: dict[str, Any]) -> None:
    ack = event["start"]["ack"]
    expected = {
        "mode": "rawburst-window", "pulse_ms": "30", "channel": "1", "center_mhz": "2412",
        "tone_k": "0", "ask": "63", "apwr_code": "32", "measured_rf_power": "false",
    }
    if any(ack.get(key) != value for key, value in expected.items()):
        raise AnalysisError("a TX_STARTING acknowledgement differs from the fixed preregistered source")
    active = event["active_tg"]
    if active.get("active") != 1 or active.get("gate") != 1 or active.get("index") != 0:
        raise AnalysisError("active TG readback did not qualify the bounded pulse")
    if active.get("remaining_us", 0) < 20_000 or active.get("rtt_ms", math.inf) > 10.0:
        raise AnalysisError("active TG remaining-time/RTT gate failed")
    stopped = event["automatic_stop"]
    required = {
        "reason": "rawburst-window-complete", "radio": "off", "shutdown_checks_passed": "1",
        "gate_off_readback": "1", "pbus_teardown_ok": "1", "manual_mode_off_readback": "1",
        "wifi_off_readback": "1", "tx_clock_disable_issued": "1", "tx_clock_readback": "false",
    }
    if any(stopped.get(key) != value for key, value in required.items()):
        raise AnalysisError("automatic TX stop/readback did not meet the preregistered gate")
    if event.get("final_gate", {}).get("reply") != "TG 0 0 0 0":
        raise AnalysisError("final TX gate readback is not off")


def analyze_capture(
    *,
    run_receipt_path: Path,
    preregistration_path: Path,
    preflight_path: Path,
    post_source_status_path: Path,
    final_hardware_status_path: Path,
    output_json: Path,
    frame_csv: Path,
) -> dict[str, Any]:
    run = json.loads(run_receipt_path.read_text(encoding="utf-8"))
    prereg = json.loads(preregistration_path.read_text(encoding="utf-8"))
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    post_source = json.loads(post_source_status_path.read_text(encoding="utf-8"))
    final_hardware = json.loads(final_hardware_status_path.read_text(encoding="utf-8"))
    if run.get("result") != "PASS" or run.get("mode") != "authorized-pilot":
        raise AnalysisError("source-on pilot receipt is not a passing authorized-pilot run")
    if run.get("iqs_duration_ms") != 4500 or run.get("iqs_command") != "RX IQS 4500 128 8 6":
        raise AnalysisError("pilot receiver window differs from preregistration v3")
    if run.get("source_port_opened") is not True or run.get("source_start_writes") != 5 or run.get("potential_source_starts") != 5:
        raise AnalysisError("pilot did not account for exactly five source start writes")
    if preflight.get("result") != "PASS" or post_source.get("result") != "PASS" or final_hardware.get("result") != "PASS":
        raise AnalysisError("one or more physical source/restore state receipts did not pass")
    if post_source.get("radio_off") is not True or post_source.get("gate_off") is not True:
        raise AnalysisError("post-pilot source status is not safely off")
    if final_hardware.get("COM16_radio_uninitialized_off") is not True or final_hardware.get("COM24_radio_gate_off") is not True:
        raise AnalysisError("final hardware disposition is not safe-off")
    if prereg.get("source_off_attempt_v3", {}).get("result") != "PASS":
        raise AnalysisError("the preregistered 4.5 s source-off admission gate did not pass")
    if output_json.exists() or frame_csv.exists():
        raise AnalysisError("refusing to overwrite an existing analysis artifact")

    iqs = run["iqs"]
    device = iqs["device_report"]
    if iqs.get("result") != "PASS" or iqs.get("errors") or iqs.get("rxidle") != "RXIDLE" or iqs.get("final_safeinfo") != EXPECTED_SAFEINFO:
        raise AnalysisError("IQS stream/teardown receipt is not clean")
    if any(device.get(key) != 0 for key in ("status", "drops", "abandoned", "stopped_by_host")):
        raise AnalysisError("IQSEND terminal status has a drop, abandonment, or host stop")
    if device.get("frames") != iqs.get("frame_count") or len(iqs.get("frames", [])) != iqs.get("frame_count"):
        raise AnalysisError("IQS frame metadata count disagrees with IQSEND")

    raw_path = run_receipt_path.parent / iqs["raw_stream"]
    raw_hash = sha256_file(raw_path)
    if raw_hash != iqs.get("raw_stream_sha256"):
        raise AnalysisError("raw IQS SHA-256 does not match the capture receipt")
    frames = parse_iqs_frames(raw_path.read_bytes(), iqs["frames"])
    if not frames:
        raise AnalysisError("IQS capture contains no frames")
    timing_audit = host_receipt_timing_audit(frames)
    if sum(frame.count for frame in frames) != iqs.get("sample_count"):
        raise AnalysisError("parsed raw sample count disagrees with IQS receipt")

    pair_records = run.get("pairs", [])
    registered_orders = tuple(tuple(item["order"]) for item in prereg["paired_design"]["randomization"]["pair_order"])
    recorded_orders = tuple(tuple(pair["order"]) for pair in pair_records)
    if len(pair_records) != 5 or recorded_orders != registered_orders:
        raise AnalysisError("physical pair order differs from the five preregistered randomized pairs")
    for pair in pair_records:
        events = pair.get("events", [])
        if len(events) != 2 or tuple(event.get("condition") for event in events) != tuple(pair["order"]):
            raise AnalysisError(f"pair {pair.get('pair')} has a condition/event order mismatch")
        for event in events:
            if event.get("condition") == "ON":
                validate_on_event(event)
            elif event.get("condition") == "OFF":
                if event.get("pre_gate", {}).get("reply") != "TG 0 0 0 0" or event.get("post_gate", {}).get("reply") != "TG 0 0 0 0":
                    raise AnalysisError("an OFF window lacked gate-off readbacks")
            else:
                raise AnalysisError("unknown condition in physical pair")

    analysis_plan = prereg["analysis_plan"]
    on_anchor = analysis_plan.get("on_window_time_anchor", "")
    if "TX_STARTING" not in on_anchor or "start.ack_ns" not in on_anchor or "30 ms" not in on_anchor:
        raise AnalysisError("preregistration does not define the ON interval host-time anchor")
    lag_bounds = analysis_plan["lag_grid"]["range_ms"]
    lag_step_ns = int(round(float(analysis_plan["lag_grid"]["step_ms"]) * NS_PER_MS))
    lag_max_ns = int(float(lag_bounds[1]) * NS_PER_MS)
    lag_grid_ns = list(range(int(float(lag_bounds[0]) * NS_PER_MS), lag_max_ns + 1, lag_step_ns))
    # The preregistered 100 ms upper bound is not an exact multiple of 4.096 ms;
    # the last included point is 98.304 ms, as stated in the registered points string.
    minimum_frames = int(analysis_plan["minimum_complete_interior_frames_per_condition_per_pair"])
    if minimum_frames != 3 or len(lag_grid_ns) != 25 or lag_grid_ns[-1] != 98_304_000:
        raise AnalysisError("lag grid or minimum interior frame threshold changed")

    pair_windows: list[list[tuple[int, int, str]]] = []
    for pair in pair_records:
        pair_windows.append([event_interval(event)[:2] + (event_interval(event)[2],) for event in pair["events"]])
    windows_by_lag: dict[int, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for lag_ns in lag_grid_ns:
        per_pair: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for intervals in pair_windows:
            stats_for_pair = []
            for start_ns, end_ns, _anchor in intervals:
                stats_for_pair.append(frame_window_stats(frames, start_ns, end_ns, lag_ns))
            per_pair.append((stats_for_pair[0], stats_for_pair[1]))
        windows_by_lag[lag_ns] = per_pair

    on_off_positions = tuple(i for i, order in enumerate(recorded_orders) if order == ("ON", "OFF"))
    observed = tuple(("ON", "OFF") if i in on_off_positions else ("OFF", "ON") for i in range(len(recorded_orders)))
    search = exact_randomization_search(
        windows_by_lag, lag_grid_ns, observed,
        minimum_frames=minimum_frames,
        on_off_count=len(on_off_positions),
    )
    pair_results: list[dict[str, Any]] = []
    if search["selected_lag_ms"] is not None:
        selected_lag_ns = int(round(search["selected_lag_ms"] * NS_PER_MS))
        selected_windows = windows_by_lag[selected_lag_ns]
        for index, (first, second) in enumerate(selected_windows):
            order = recorded_orders[index]
            by_condition = {order[0]: first, order[1]: second}
            delta = search["selected_pair_deltas_db"][index]
            pair_results.append({
                "pair": index + 1,
                "recorded_order": list(order),
                "off_median_frame_power_code2": by_condition["OFF"]["median_frame_power_code2"],
                "on_median_frame_power_code2": by_condition["ON"]["median_frame_power_code2"],
                "delta_db": delta,
                "positive": delta > 0,
                "off_window": by_condition["OFF"],
                "on_window": by_condition["ON"],
            })

    max_lag_ns = lag_grid_ns[-1]
    best_lags_ns = [int(round(value * NS_PER_MS)) for value in search["observed_best_lags_ms"]]
    pair_deltas_db = search["selected_pair_deltas_db"]
    boundary_best = any(lag == 0 or lag == max_lag_ns for lag in best_lags_ns) if best_lags_ns else None
    positive_pairs = sum(delta > 0 for delta in pair_deltas_db)
    median_effect = statistics.median(pair_deltas_db) if pair_deltas_db else None
    thresholds = analysis_plan["minimum_effect_and_decision"]
    all_pairs_valid = bool(pair_results) and len(pair_results) == int(thresholds["minimum_valid_pairs"]) and all(
        pair["off_window"]["frame_count"] >= minimum_frames and pair["on_window"]["frame_count"] >= minimum_frames
        for pair in pair_results
    )
    tests = {
        "all_five_pairs_valid": all_pairs_valid,
        "minimum_positive_pairs_met": positive_pairs >= int(thresholds["minimum_positive_pairs"]),
        "median_paired_effect_met": median_effect is not None and median_effect >= float(thresholds["minimum_median_paired_effect_db"]),
        "lag_adjusted_exact_p_met": search["lag_adjusted_exact_p"] is not None and search["lag_adjusted_exact_p"] <= float(thresholds["maximum_lag_adjusted_p"]),
        "best_lag_not_grid_boundary": boundary_best is False,
        "complete_preregistered_lag_grid_evaluable": search["lag_grid_complete"],
        "host_receipt_axis_physically_consistent": timing_audit["host_receipt_axis_physically_consistent"],
    }
    candidate = all(tests.values())

    frame_csv.parent.mkdir(parents=True, exist_ok=True)
    with frame_csv.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(asdict(frames[0]).keys()))
        writer.writeheader()
        writer.writerows(asdict(frame) for frame in frames)

    result = {
        "schema": "sdr8266-cross-family-iqs-paired-analysis/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "disposition": "EXPLORATORY_SOURCE_ASSOCIATION_LEAD" if candidate else "INCONCLUSIVE",
        "claim_scope": "Relative changes in uncalibrated ESP32-S3 native IQS sample-code power associated with the pre-registered COM24 pulse windows only. Not calibrated RF amplitude, frequency, sensitivity, bandwidth, emission level, or compliance.",
        "inputs": {
            "preregistration": preregistration_path.as_posix(),
            "preregistration_sha256": sha256_file(preregistration_path),
            "run_receipt": run_receipt_path.as_posix(),
            "run_receipt_sha256": sha256_file(run_receipt_path),
            "raw_iqs": raw_path.as_posix(),
            "raw_iqs_sha256": raw_hash,
            "source_preflight": preflight_path.as_posix(),
            "post_source_status": post_source_status_path.as_posix(),
            "final_hardware_status": final_hardware_status_path.as_posix(),
            "frame_power_csv": frame_csv.name,
            "frame_power_csv_sha256": sha256_file(frame_csv),
        },
        "capture_integrity": {
            "result": iqs["result"],
            "frame_count": len(frames),
            "complex_pairs": sum(frame.count for frame in frames),
            "device_report": device,
            "frame_crc_sequence_index_flags_errors": 0,
            "source_start_writes": run["source_start_writes"],
            "potential_source_starts": run["potential_source_starts"],
            "source_final_radio_gate_off": post_source["radio_off"] and post_source["gate_off"],
        },
        "host_receipt_timing_audit": timing_audit,
        "metric": {
            "definition": "Per-frame uncentered mean(I^2+Q^2), then median frame power inside each complete interior condition window; pair delta is 10*log10(median_on/median_off).",
            "representation": "Interleaved signed 8-bit I,Q complex samples, 125000 pairs/s; raw CRC32 rechecked independently.",
            "on_window_anchor": analysis_plan["on_window_time_anchor"],
            "off_window_anchor": "runner-recorded 30 ms OFF window start/end",
        },
        "lag_search": {
            "registered_grid_ms": [lag / NS_PER_MS for lag in lag_grid_ns],
            "minimum_complete_frames_per_condition_per_pair": minimum_frames,
            "eligible_lag_count": search["eligible_lag_count"],
            "complete_grid_evaluable": search["lag_grid_complete"],
            "selected_lag_ms": search["selected_lag_ms"],
            "all_observed_best_lags_ms": search["observed_best_lags_ms"],
            "boundary_best": boundary_best,
            "observed_mean_delta_by_lag": search["observed_mean_by_lag"],
        },
        "paired_results_at_selected_lag": pair_results,
        "summary": {
            "selected_mean_delta_db": search["selected_mean_delta_db"],
            "median_paired_effect_db": median_effect,
            "positive_pairs": positive_pairs,
            "lag_adjusted_exact_p": search["lag_adjusted_exact_p"],
        },
        "exact_randomization": {
            "procedure": "Enumerate all balanced assignments choosing two ON_OFF positions among five, in itertools.combinations order; for each, repeat the full common lag search and retain the maximum mean paired delta.",
            "observed_pair_order": [list(order) for order in recorded_orders],
            "observed_maximum_mean_delta_db": search["observed_maximum_mean_delta_db"],
            "lag_adjusted_exact_p": search["lag_adjusted_exact_p"],
            "permutation_maxima": search["permutation_maxima"],
        },
        "acceptance_thresholds": thresholds,
        "acceptance_checks": tests,
        "notes": [
            "No capture frame was excluded based on its measured power; only frames not wholly inside a condition window at a given common lag were excluded by the registered edge rule.",
            "The measured source is the ESP8266’s reported fixed LOW_POWER_ISM_2412 configuration; RF output power and spectrum were not independently measured.",
            "An INCONCLUSIVE result is not evidence of no response. Do not add pulses or expand the lag range under this preregistration.",
            "The host-time sample-axis validity check is an independent physical-consistency gate; a shared lag cannot correct adjacent inferred sample intervals that overlap.",
        ],
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-receipt", type=Path, required=True)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--post-source-status", type=Path, required=True)
    parser.add_argument("--final-hardware-status", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--frame-csv", type=Path, required=True)
    args = parser.parse_args()
    result = analyze_capture(
        run_receipt_path=args.run_receipt,
        preregistration_path=args.preregistration,
        preflight_path=args.preflight,
        post_source_status_path=args.post_source_status,
        final_hardware_status_path=args.final_hardware_status,
        output_json=args.output_json,
        frame_csv=args.frame_csv,
    )
    print(json.dumps({
        "disposition": result["disposition"],
        "selected_lag_ms": result["lag_search"]["selected_lag_ms"],
        "mean_delta_db": result["summary"]["selected_mean_delta_db"],
        "median_delta_db": result["summary"]["median_paired_effect_db"],
        "positive_pairs": result["summary"]["positive_pairs"],
        "lag_adjusted_exact_p": result["summary"]["lag_adjusted_exact_p"],
        "acceptance_checks": result["acceptance_checks"],
        "output_json": args.output_json.as_posix(),
        "frame_csv": args.frame_csv.as_posix(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
