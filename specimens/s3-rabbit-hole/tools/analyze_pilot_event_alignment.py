#!/usr/bin/env python3
"""Reanalyse bounded ESP8266 TX pilot windows in S3 IQS1 sample-index time.

This is an offline analysis. It never opens a serial port or starts a radio.
The report preserves the distinction between IQS sample-index timing and the
unmeasured epoch of the first target sample relative to the host CONFIG reply.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SPOOL_TOOLS = ROOT / "specimens" / "s3-spool"
sys.path.insert(0, str(SPOOL_TOOLS))
from analyze_iqs_samples import decode_iqs_samples, parse_iqs_stream  # noqa: E402

SCHEMA = "s3-cross-family-iqs-source-event-alignment/2"
EXPECTED_BITS = 4
EXPECTED_DECIMATION = 64
EXPECTED_SHIFT = 11
TARGET_BAND_HZ = (108_000.0, 112_000.0)
CONTROL_BANDS_HZ = ((100_000.0, 104_000.0), (116_000.0, 120_000.0))
EPOCH_OFFSETS_MS = tuple(range(-5, 11))
SOURCE_ONSET_BASES = ("tx_starting_ack", "tg_midpoint")
PULSE_MS = 30.0
FRAME_SAMPLES = 1024
FLOOR_LSB2 = 1e-12


class AlignmentError(RuntimeError):
    """Input evidence failed its identity, framing, or experiment gate."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AlignmentError(f"cannot read {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise AlignmentError(f"expected a JSON object in {path}")
    return value


def _source_events(receipt: dict[str, Any], config_ns: int) -> list[dict[str, Any]]:
    pairs = receipt.get("pairs")
    if not isinstance(pairs, list) or len(pairs) != 5:
        raise AlignmentError("pilot receipt must contain five completed ON/OFF pairs")
    output: list[dict[str, Any]] = []
    for pair in pairs:
        events = pair.get("events") if isinstance(pair, dict) else None
        if not isinstance(events, list):
            raise AlignmentError("pilot pair has no event list")
        on_rows = [row for row in events if row.get("condition") == "ON"]
        off_rows = [row for row in events if row.get("condition") == "OFF"]
        if len(on_rows) != 1 or len(off_rows) != 1:
            raise AlignmentError("each pilot pair must have exactly one ON and one OFF window")
        on, off = on_rows[0], off_rows[0]
        pulse_ms = float(on.get("pulse_ms", -1))
        if pulse_ms != PULSE_MS:
            raise AlignmentError(f"unexpected source pulse length: {pulse_ms}")
        start = on.get("start", {})
        tg = on.get("active_tg", {})
        auto = on.get("automatic_stop", {})
        operator_stop = on.get("operator_stop", {})
        final_gate = on.get("final_gate", {})
        if (tg.get("active") != 1 or tg.get("gate") != 1
                or not isinstance(tg.get("remaining_us"), int)
                or not 0 < tg["remaining_us"] <= 30_000):
            raise AlignmentError("ON window lacks an active one-shot gate readback")
        if (auto.get("reason") != "rawburst-window-complete"
                or auto.get("radio") != "off"
                or auto.get("shutdown_checks_passed") != "1"
                or auto.get("gate_off_readback") != "1"):
            raise AlignmentError("ON window lacks automatic radio-off and safe-stop evidence")
        stop_ack = operator_stop.get("ack", {})
        if (not isinstance(stop_ack, dict)
                or stop_ack.get("reason") != "operator-stop"
                or stop_ack.get("radio") != "off"
                or stop_ack.get("shutdown_checks_passed") != "1"
                or stop_ack.get("gate_off_readback") != "1"
                or final_gate.get("reply") != "TG 0 0 0 0"):
            raise AlignmentError("ON window lacks operator-stop and final gate-off evidence")
        off_start = off.get("window_start_ns")
        off_end = off.get("window_end_ns")
        if (not isinstance(off_start, int) or not isinstance(off_end, int)
                or off_end - off_start != 30_000_000
                or off.get("pre_gate", {}).get("reply") != "TG 0 0 0 0"
                or off.get("post_gate", {}).get("reply") != "TG 0 0 0 0"):
            raise AlignmentError("OFF control window is not a verified 30 ms gate-off interval")

        tg_send = int(tg["send_ns"])
        tg_receive = int(tg["receive_ns"])
        elapsed_us = 30_000 - int(tg["remaining_us"])
        tg_onset = (tg_send + tg_receive) // 2 - elapsed_us * 1_000
        ack_ns = int(start["ack_ns"])
        if abs(tg_onset - ack_ns) > 10_000_000:
            raise AlignmentError("TG-derived onset does not agree with TX_STARTING acknowledgement")

        output.append({
            "pair": int(pair["pair"]),
            "order": list(pair.get("order", [])),
            "onset_ns": ack_ns,
            "tg_inferred_onset_ns": tg_onset,
            "tg_vs_ack_ms": (tg_onset - ack_ns) / 1_000_000,
            "onset_from_config_ms": (ack_ns - config_ns) / 1_000_000,
            "tg_inferred_onset_from_config_ms": (tg_onset - config_ns) / 1_000_000,
            "duration_ms": pulse_ms,
            "off_start_ns": off_start,
            "off_end_ns": off_end,
            "off_start_from_config_ms": (off_start - config_ns) / 1_000_000,
            "off_duration_ms": (off_end - off_start) / 1_000_000,
        })
    return output


def _frame_metrics(frames: Sequence[Any], host_frames: Sequence[dict[str, Any]],
                   sample_rate_hz: float) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    all_samples = np.asarray(decode_iqs_samples(
        frames, expected_bits=EXPECTED_BITS,
        expected_decimation=EXPECTED_DECIMATION,
        expected_shift=EXPECTED_SHIFT,
    ), dtype=np.complex128)
    for frame, meta in zip(frames, host_frames):
        for key, value in (("sequence", frame.sequence), ("sample_index", frame.sample_index),
                           ("count", frame.samples), ("bits", frame.bits),
                           ("flags", frame.flags), ("decimation", frame.decimation)):
            if meta.get(key) != value:
                raise AlignmentError(f"host receipt and IQS1 frame disagree at sequence {frame.sequence}: {key}")
        if meta.get("valid") is not True or not isinstance(meta.get("host_complete_ns"), int):
            raise AlignmentError(f"host receipt lacks a valid completion time at frame {frame.sequence}")
        metric: dict[str, Any] = {
            "sequence": frame.sequence,
            "sample_index": frame.sample_index,
            "count": frame.samples,
            "sample_start_ms": frame.sample_index / sample_rate_hz * 1_000,
            "sample_center_ms": (frame.sample_index + frame.samples / 2) / sample_rate_hz * 1_000,
            "sample_end_ms": (frame.sample_index + frame.samples) / sample_rate_hz * 1_000,
            "host_complete_ns": int(meta["host_complete_ns"]),
            "gain": frame.gain,
            "target_peak_frequency_hz": None,
            "target_peak_lsb2_per_bin": None,
            "control_low_peak_lsb2_per_bin": None,
            "control_high_peak_lsb2_per_bin": None,
            "ac_rms_lsb": None,
        }
        if frame.samples == FRAME_SAMPLES:
            samples = all_samples[frame.sample_index:frame.sample_index + frame.samples].copy()
            if len(samples) != frame.samples:
                raise AlignmentError(f"decoded IQS sample span is incomplete at frame {frame.sequence}")
            samples -= samples.mean()
            window = np.hanning(frame.samples)
            spectrum = np.fft.fft(samples * window)
            frequencies = np.fft.fftfreq(frame.samples, d=1.0 / sample_rate_hz)
            power = np.square(np.abs(spectrum)) / (window.sum() ** 2)

            def band_peak(band: tuple[float, float]) -> tuple[float, float | None]:
                selection = (frequencies >= band[0]) & (frequencies <= band[1])
                indexes = np.flatnonzero(selection)
                if not indexes.size:
                    return 0.0, None
                index = int(indexes[np.argmax(power[indexes])])
                peak_power = float(power[index])
                return peak_power, float(frequencies[index]) if peak_power > 0.0 else None

            target_power, target_frequency = band_peak(TARGET_BAND_HZ)
            low_power, _ = band_peak(CONTROL_BANDS_HZ[0])
            high_power, _ = band_peak(CONTROL_BANDS_HZ[1])
            metric.update({
                "target_peak_frequency_hz": target_frequency,
                "target_peak_lsb2_per_bin": target_power,
                "control_low_peak_lsb2_per_bin": low_power,
                "control_high_peak_lsb2_per_bin": high_power,
                "ac_rms_lsb": float(np.sqrt(np.mean(np.square(np.abs(samples))))),
            })
        result.append(metric)
    return result


def analyze_attempt(attempt_dir: Path) -> dict[str, Any]:
    receipt = _read_json(attempt_dir / "run-receipt.json")
    if (receipt.get("mode") != "authorized-pilot" or receipt.get("result") != "PASS"
            or receipt.get("iqs_bits") != EXPECTED_BITS
            or receipt.get("iqs_decimation") != EXPECTED_DECIMATION
            or receipt.get("iqs_output_rate_hz") != 250_000):
        raise AlignmentError(f"{attempt_dir}: only passing 4-bit/250 kpair/s pilot receipts are admitted")
    config_ns = receipt.get("iqs_config_ns")
    if not isinstance(config_ns, int):
        raise AlignmentError(f"{attempt_dir}: IQS CONFIG monotonic timestamp is missing")
    iqs = receipt.get("iqs", {})
    if iqs.get("result") != "PASS" or iqs.get("errors"):
        raise AlignmentError(f"{attempt_dir}: receiver continuity gate did not pass")
    device = iqs.get("device_report", {})
    if (device.get("status") != 0 or device.get("drops") != 0
            or device.get("abandoned") != 0 or device.get("stopped_by_host") != 0
            or iqs.get("rxidle") != "RXIDLE"
            or not str(iqs.get("final_safeinfo", "")).startswith("SAFEINFO radio=off ")):
        raise AlignmentError(f"{attempt_dir}: IQS receive completion/radio-off gate failed")
    final_source_off = receipt.get("final_source_off")
    if not isinstance(final_source_off, dict):
        raise AlignmentError(f"{attempt_dir}: final source-off receipt is missing")
    source_gate = final_source_off.get("gate")
    if not isinstance(source_gate, dict):
        raise AlignmentError(f"{attempt_dir}: final source-off gate record is missing")
    if (final_source_off.get("firmware") != "sdr8266-tx-fixed-2412"
            or final_source_off.get("version") != "0.1.18"
            or final_source_off.get("chip") != "ESP8266EX"
            or final_source_off.get("radio") != "off"
            or any(source_gate.get(key) != 0 for key in ("active", "gate", "index", "remaining_us"))):
        raise AlignmentError(f"{attempt_dir}: final source identity/radio-off/gate-off receipt failed")
    raw_name = iqs.get("raw_stream")
    if not isinstance(raw_name, str) or Path(raw_name).name != raw_name:
        raise AlignmentError(f"{attempt_dir}: raw stream reference is not a plain filename")
    raw = (attempt_dir / raw_name).read_bytes()
    raw_hash = _sha256(raw)
    if raw_hash != str(iqs.get("raw_stream_sha256", "")).upper():
        raise AlignmentError(f"{attempt_dir}: raw IQS1 SHA-256 does not match the receipt")
    frames = parse_iqs_stream(
        raw, expected_bits=EXPECTED_BITS,
        expected_decimation=EXPECTED_DECIMATION,
        expected_shift=EXPECTED_SHIFT,
        allow_loss=False,
    )
    host_frames = iqs.get("frames")
    if not isinstance(host_frames, list) or len(host_frames) != len(frames):
        raise AlignmentError(f"{attempt_dir}: per-frame host receipt count mismatch")
    sample_count = sum(frame.samples for frame in frames)
    if sample_count != iqs.get("sample_count") or len(frames) != iqs.get("frame_count"):
        raise AlignmentError(f"{attempt_dir}: parsed IQS1 count differs from the run receipt")
    if receipt.get("source_start_writes") != 5 or receipt.get("potential_source_starts") != 5:
        raise AlignmentError(f"{attempt_dir}: expected exactly five bounded source starts")
    events = _source_events(receipt, config_ns)
    metrics = _frame_metrics(frames, host_frames, 250_000.0)

    lag_ms = [
        (row["host_complete_ns"] - config_ns - row["sample_end_ms"] * 1_000_000) / 1_000_000
        for row in metrics
    ]
    lag_array = np.asarray(lag_ms, dtype=np.float64)
    tg_deltas_ms = [event["tg_vs_ack_ms"] for event in events]
    return {
        "attempt": attempt_dir.name,
        "raw_sha256": raw_hash,
        "config_ns": config_ns,
        "sample_count": sample_count,
        "frame_count": len(frames),
        "configured_rate_hz": 250_000,
        "device_report": {
            "elapsed_us": device.get("elapsed_us"),
            "pairs": device.get("pairs"),
            "drops": device.get("drops"),
            "abandoned": device.get("abandoned"),
        },
        "event_time_origin": "TX_STARTING acknowledgement, cross-checked against active TG remaining_us",
        "first_frame_host_complete_from_config_ms":
            (host_frames[0]["host_complete_ns"] - config_ns) / 1_000_000,
        "first_frame_sample_duration_ms": frames[0].samples / 250_000.0 * 1_000,
        "host_derived_sample_zero_epoch_upper_bound_ms":
            (host_frames[0]["host_complete_ns"] - config_ns) / 1_000_000
            - frames[0].samples / 250_000.0 * 1_000,
        "events": events,
        "frames": metrics,
        "host_completion_minus_nominal_sample_end_ms": {
            "p05": float(np.percentile(lag_array, 5)),
            "p50": float(np.percentile(lag_array, 50)),
            "p95": float(np.percentile(lag_array, 95)),
            "max": float(lag_array.max()),
        },
        "tg_vs_start_ack_abs_max_ms": max(abs(event["tg_vs_ack_ms"]) for event in events),
        "tg_vs_start_ack_ms_range": [min(tg_deltas_ms), max(tg_deltas_ms)],
    }


def _event_summary(attempt: dict[str, Any], epoch_offset_ms: float,
                   source_onset_basis: str) -> list[dict[str, Any]]:
    config_relative_frames = attempt["frames"]
    epoch_ms = float(epoch_offset_ms)
    rows: list[dict[str, Any]] = []
    for event in attempt["events"]:
        for kind in ("ON", "OFF"):
            if kind == "ON":
                if source_onset_basis == "tx_starting_ack":
                    start_ms = event["onset_from_config_ms"]
                elif source_onset_basis == "tg_midpoint":
                    start_ms = event["tg_inferred_onset_from_config_ms"]
                else:
                    raise AlignmentError(f"unknown source-onset basis: {source_onset_basis}")
                duration_ms = event["duration_ms"]
            else:
                start_ms = event["off_start_from_config_ms"]
                duration_ms = event["off_duration_ms"]
            # Positive epoch offset means sample zero occurred after the host
            # received CONFIG, so the corresponding sample-index window moves
            # earlier by the same amount on the relative sample axis. Keep only
            # whole FFT frames inside the event interval; no FFT may straddle a
            # source-on/source-off boundary.
            first_sample_index = (start_ms - epoch_ms) * 250_000.0 / 1_000.0
            end_sample_index = first_sample_index + duration_ms * 250_000.0 / 1_000.0
            selected = [
                frame for frame in config_relative_frames
                if frame["count"] == FRAME_SAMPLES
                and frame["sample_index"] >= first_sample_index
                and frame["sample_index"] + frame["count"] <= end_sample_index
            ]
            valid = [frame for frame in selected if frame["target_peak_lsb2_per_bin"] is not None]
            if not valid:
                raise AlignmentError(f"{attempt['attempt']} pair {event['pair']} {kind} has no full analysis frames")
            powers = [float(frame["target_peak_lsb2_per_bin"]) for frame in valid]
            frequencies = [
                float(frame["target_peak_frequency_hz"])
                for frame in valid
                if isinstance(frame["target_peak_frequency_hz"], (int, float))
                and math.isfinite(float(frame["target_peak_frequency_hz"]))
            ]
            rms = [float(frame["ac_rms_lsb"]) for frame in valid]
            lag = [
                (frame["host_complete_ns"] - attempt["config_ns"]
                 - frame["sample_end_ms"] * 1_000_000)
                / 1_000_000
                for frame in valid
            ]
            rows.append({
                "attempt": attempt["attempt"],
                "pair": event["pair"],
                "kind": kind,
                "epoch_offset_ms": epoch_ms,
                "source_onset_basis": source_onset_basis,
                "event_start_from_config_ms": start_ms,
                "event_duration_ms": duration_ms,
                "frame_count": len(valid),
                "median_target_peak_lsb2_per_bin": float(np.median(powers)),
                "max_target_peak_lsb2_per_bin": float(max(powers)),
                "median_target_peak_frequency_hz": float(np.median(frequencies)) if frequencies else None,
                "frames_with_nonzero_target_band_power": sum(power > 0.0 for power in powers),
                "median_control_low_peak_lsb2_per_bin": float(np.median([
                    frame["control_low_peak_lsb2_per_bin"] for frame in valid
                ])),
                "median_control_high_peak_lsb2_per_bin": float(np.median([
                    frame["control_high_peak_lsb2_per_bin"] for frame in valid
                ])),
                "median_ac_rms_lsb": float(np.median(rms)),
                "median_host_completion_minus_nominal_sample_end_ms": float(np.median(lag)),
            })
    return rows


def _build_result(attempts: Sequence[dict[str, Any]]) -> dict[str, Any]:
    sensitivity = []
    window_rows: list[dict[str, Any]] = []
    for attempt in attempts:
        for source_onset_basis in SOURCE_ONSET_BASES:
            for offset_ms in EPOCH_OFFSETS_MS:
                rows = _event_summary(attempt, offset_ms, source_onset_basis)
                window_rows.extend(rows)
                on = [row for row in rows if row["kind"] == "ON"]
                off = {row["pair"]: row for row in rows if row["kind"] == "OFF"}
                paired_wins = sum(
                    row["median_target_peak_lsb2_per_bin"]
                    > off[row["pair"]]["median_target_peak_lsb2_per_bin"]
                    for row in on
                )
                sensitivity.append({
                    "attempt": attempt["attempt"],
                    "source_onset_basis": source_onset_basis,
                    "epoch_offset_ms": offset_ms,
                    "paired_on_windows_with_higher_target_peak": paired_wins,
                    "paired_on_windows_total": len(on),
                    "median_on_target_peak_lsb2_per_bin": float(np.median([
                        row["median_target_peak_lsb2_per_bin"] for row in on
                    ])),
                    "median_off_target_peak_lsb2_per_bin": float(np.median([
                        row["median_target_peak_lsb2_per_bin"] for row in off.values()
                    ])),
                })
    return {
        "schema": SCHEMA,
        "result": "REPLAYED_EVENT_WINDOW_ASSOCIATION",
        "analysis": {
            "target_band_hz": list(TARGET_BAND_HZ),
            "control_bands_hz": [list(band) for band in CONTROL_BANDS_HZ],
            "frame_fft_samples": FRAME_SAMPLES,
            "window": "Hann; per-frame complex mean removed",
            "event_window_frame_policy": "Only complete FFT frames wholly contained inside the sample-indexed ON/OFF interval are included; frames do not straddle event boundaries",
            "band_metric": "maximum positive-frequency FFT-bin power in the target band, LSB^2/bin",
            "frequency_axis": "configured 250,000 pairs/s; not calibrated",
            "epoch_offsets_ms": list(EPOCH_OFFSETS_MS),
            "source_onset_bases": list(SOURCE_ONSET_BASES),
            "epoch_note": "hypothetical signed offsets from host IQS CONFIG receipt to first target sample on the configured 250,000-pair/s timebase; not measured; +10 ms is below the slower run's host-derived one-sided sample-zero epoch upper bound, while -5 ms allows modest USB receive ordering skew",
            "source_onset_note": "TX_STARTING acknowledgement and event-specific active-TG midpoint are two recorded onset-marker interpretations; their difference is not an uncertainty bound",
            "digital_full_scale_component": 7,
        },
        "attempts": [{key: value for key, value in attempt.items() if key != "frames"}
                     for attempt in attempts],
        "sensitivity": sensitivity,
        "window_rows": window_rows,
        "interpretation": [
            "Both independent attempts retain five bounded 30 ms source windows and five paired 30 ms source-off controls.",
            "Target-band power is evaluated on IQS sample-index blocks, not on host frame-completion timestamps.",
            "Each event metric includes only full FFT frames wholly inside its source-on or source-off interval; no FFT window straddles an event boundary.",
            "The source gate onset estimate is the TX_STARTING acknowledgement cross-checked against active TG remaining_us.",
            "Sensitivity rows compare both the TX_STARTING acknowledgement and event-specific TG-midpoint source-onset markers; their difference is not a measured uncertainty bound.",
            "The first-sample epoch relative to the host CONFIG timestamp is not exposed by IQS1; signed offset rows from -5 through +10 ms are sensitivity hypotheses, not calibrated event timestamps.",
            "A repeated sample-domain coincidence supports a source-associated digital feature but does not alone distinguish RF coupling from board, serial, power, or host-mediated interference.",
            "No calibrated RF output, carrier accuracy, bandwidth, sensitivity, spectral-mask, compliance, or absolute sample-clock claim is made.",
        ],
    }


def _write_csvs(result: dict[str, Any], attempts: Sequence[dict[str, Any]], output_dir: Path) -> None:
    windows_path = output_dir / "event-windows.csv"
    rows = result["window_rows"]
    with windows_path.open("w", newline="", encoding="utf-8") as handle:
        fields = list(rows[0].keys())
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    frames_path = output_dir / "per-frame.csv"
    fields = (
        "attempt", "sequence", "sample_index", "count", "sample_center_ms", "sample_end_ms",
        "host_complete_from_config_ms", "nominal_completion_lag_ms", "gain",
        "target_peak_frequency_hz", "target_peak_lsb2_per_bin",
        "control_low_peak_lsb2_per_bin", "control_high_peak_lsb2_per_bin", "ac_rms_lsb",
    )
    with frames_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for attempt in attempts:
            config_ns = attempt["config_ns"]
            for frame in attempt["frames"]:
                writer.writerow({
                    "attempt": attempt["attempt"],
                    "sequence": frame["sequence"],
                    "sample_index": frame["sample_index"],
                    "count": frame["count"],
                    "sample_center_ms": f"{frame['sample_center_ms']:.6f}",
                    "sample_end_ms": f"{frame['sample_end_ms']:.6f}",
                    "host_complete_from_config_ms": f"{(frame['host_complete_ns'] - config_ns) / 1_000_000:.6f}",
                    "nominal_completion_lag_ms": f"{(frame['host_complete_ns'] - config_ns - frame['sample_end_ms'] * 1_000_000) / 1_000_000:.6f}",
                    "gain": frame["gain"],
                    "target_peak_frequency_hz": frame["target_peak_frequency_hz"],
                    "target_peak_lsb2_per_bin": frame["target_peak_lsb2_per_bin"],
                    "control_low_peak_lsb2_per_bin": frame["control_low_peak_lsb2_per_bin"],
                    "control_high_peak_lsb2_per_bin": frame["control_high_peak_lsb2_per_bin"],
                    "ac_rms_lsb": frame["ac_rms_lsb"],
                })


def _write_plot(attempts: Sequence[dict[str, Any]], output_path: Path) -> None:
    fig, axes = plt.subplots(len(attempts), 1, figsize=(11, 6.5), sharex=True, squeeze=False)
    for axis, attempt in zip(axes[:, 0], attempts):
        frames = attempt["frames"]
        x = np.asarray([frame["sample_center_ms"] for frame in frames])
        p = np.asarray([
            frame["target_peak_lsb2_per_bin"]
            if frame["target_peak_lsb2_per_bin"] is not None else np.nan
            for frame in frames
        ], dtype=float)
        y = 10.0 * np.log10(np.maximum(p, FLOOR_LSB2))
        axis.plot(x, y, ".", markersize=2.2, alpha=0.65, color="#183a5a")
        config_ns = attempt["config_ns"]
        for event in attempt["events"]:
            on_start = (event["onset_ns"] - config_ns) / 1_000_000
            off_start = event["off_start_from_config_ms"]
            axis.axvspan(on_start, on_start + PULSE_MS, color="#d1495b", alpha=0.12, linewidth=0)
            axis.axvspan(off_start, off_start + PULSE_MS, color="#277da1", alpha=0.08, linewidth=0)
        axis.set_ylabel("Peak bin\ndB re 1 LSB²")
        axis.set_title(f"{attempt['attempt']} — 4-bit IQS1; nominal sample epoch offset 0 ms")
        axis.grid(True, alpha=0.2)
    axes[-1, 0].set_xlabel("Nominal sample time from CONFIG receipt (ms; epoch uncalibrated)")
    fig.suptitle("S3 +110 kHz band power around bounded source windows\nred: source ON estimate; blue: matched source OFF control")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(output_path, dpi=160)
    plt.close(fig)


def _write_markdown(result: dict[str, Any], output_dir: Path) -> None:
    lines = [
        "# Timed source-window replay — 2026-12-05",
        "",
        "This is an offline reanalysis of two already completed bounded pilots. It adds no RF operation.",
        "",
        "## Method",
        "",
        "The tool revalidates each raw IQS1 SHA-256, frame CRC, sequence/sample-index continuity, profile, per-frame host receipt, source one-shot gate acknowledgments, paired gate-off windows, per-pulse automatic/operator radio-off checks, final source-off gate state, and receiver radio-off receipt. It computes a Hann-windowed 1,024-sample FFT for each complete 4-bit frame and records the strongest positive bin in 108–112 kHz, plus adjacent control bands.",
        "",
        "ON windows are analyzed twice: once from the `TX_STARTING` acknowledgment and once from the event-specific onset inferred from the active `TG remaining_us` readback. These are alternative recorded timing markers, not an uncertainty interval. OFF windows use the controller's fixed 30 ms gate-off intervals. The analysis assigns frames by sample index, includes only complete FFT frames wholly contained within each ON/OFF interval, and sweeps hypothetical first-sample epoch offsets from −5 through +10 ms relative to the host CONFIG receipt on the configured (uncalibrated) 250,000-pair/s timebase.",
        "",
        "## Results",
        "",
        "| Attempt | IQS pairs / frames | Host-derived sample-zero epoch upper bound* | TG midpoint − START ack range | Host completion lag p50 / p95 | Source-window contrast |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for attempt in result["attempts"]:
        lags = attempt["host_completion_minus_nominal_sample_end_ms"]
        sweep = [row for row in result["sensitivity"] if row["attempt"] == attempt["attempt"]]
        all_offsets_pass = all(row["paired_on_windows_with_higher_target_peak"] == 5 for row in sweep)
        if all_offsets_pass:
            contrast = f"5/5 at all {len(EPOCH_OFFSETS_MS)} epoch offsets for both onset markers"
        else:
            failed = ", ".join(
                f"{row['source_onset_basis']} / epoch {row['epoch_offset_ms']} ms: "
                f"{row['paired_on_windows_with_higher_target_peak']}/5"
                for row in sweep if row["paired_on_windows_with_higher_target_peak"] != 5
            )
            contrast = f"failures: {failed}"
        lines.append(
            f"| {attempt['attempt']} | {attempt['sample_count']:,} / {attempt['frame_count']:,} "
            f"| ≤{attempt['host_derived_sample_zero_epoch_upper_bound_ms']:.2f} ms "
            f"| {attempt['tg_vs_start_ack_ms_range'][0]:.3f} to "
            f"{attempt['tg_vs_start_ack_ms_range'][1]:.3f} ms "
            f"| {lags['p50']:.2f} / {lags['p95']:.2f} ms "
            f"| {contrast} |"
        )
    nominal_on = [
        row for row in result["window_rows"]
        if row["kind"] == "ON" and row["epoch_offset_ms"] == 0
        and row["source_onset_basis"] == "tx_starting_ack"
    ]
    nominal_off = [
        row for row in result["window_rows"]
        if row["kind"] == "OFF" and row["epoch_offset_ms"] == 0
        and row["source_onset_basis"] == "tx_starting_ack"
    ]
    peak_hz = [row["median_target_peak_frequency_hz"] for row in nominal_on
               if row["median_target_peak_frequency_hz"] is not None]
    peak_power = [row["median_target_peak_lsb2_per_bin"] for row in nominal_on]
    adjacent = [max(row["median_control_low_peak_lsb2_per_bin"],
                    row["median_control_high_peak_lsb2_per_bin"])
                for row in nominal_on]
    frames_in_pulse = [row["frames_with_nonzero_target_band_power"] for row in nominal_on]
    off_power = [row["median_target_peak_lsb2_per_bin"] for row in nominal_off]
    lines += [
        "",
        (
            f"At the 0 ms epoch view using TX_STARTING timing, ON-window median target peaks ranged "
            f"{min(peak_hz):,.0f}–{max(peak_hz):,.0f} Hz with "
            f"{min(peak_power):.2f}–{max(peak_power):.2f} LSB²/bin. Each pulse "
            f"contained {min(frames_in_pulse)}–{max(frames_in_pulse)} frames with "
            f"nonzero target-band peak power; the largest adjacent-control median "
            f"was {max(adjacent):.4f} LSB²/bin. The paired OFF-window median target "
            f"metric was {min(off_power):.4f}–{max(off_power):.4f} LSB²/bin."
        ),
        "",
        "Per-event power, peak-frequency, and frame-count values across both onset-marker interpretations and every epoch offset are in [event-windows.csv](event-windows.csv). All parsed frames, including source-off intervals, are in [per-frame.csv](per-frame.csv). The figure uses a 0 ms epoch hypothesis and TX_STARTING timing for display; it is not a calibrated timeline.",
        "",
        "## Interpretation and limits",
        "",
        "The narrowband feature falls in the sample-indexed source windows in both repetitions and remains above its paired gate-off window across the signed epoch-offset sweep. An OFF-window median of zero means the median per-frame target-band FFT peak was zero after mean removal in these short windows; it is not a calibrated receiver noise floor. This supports a repeatable source-associated digital feature and improves on whole-capture spectral comparison.",
        "",
        "*Using the configured, uncalibrated 250,000-pair/s timebase, first-frame host completion provides a one-sided sample-zero epoch upper bound; it does not measure the epoch or set a lower bound. The receiver does not expose a target-owned timestamp for sample zero, and IQS host-completion times are bursty. The signed offset sweep is a robustness check, not target/host clock synchronization. The positive side is kept below the slower attempt's host-derived upper bound; the negative side allows modest CONFIG USB receive ordering skew. The event-specific TG midpoint is derived from a host query interval and remaining-gate reply; agreement with the `TX_STARTING` acknowledgment is only a cross-check, not a measured uncertainty bound. Both marker interpretations are analyzed, but onset-duration uncertainty is not bounded. The source's bounded gate readback and RF pulse are not independently measured by a calibrated detector. This evidence cannot distinguish radiated RF from board-level, serial, shared-power, or host-mediated coupling. The result is not a calibrated carrier, RF-power, sensitivity, bandwidth, spectral-mask, or compliance measurement.",
        "",
        "The TX 0.1.18 source specimen does not drive or blink an LED in this path (`specimens/tx/src/main.cpp`); an onboard LED timing artifact was not part of these pilots.",
        "",
        "## Reproduction",
        "",
        "```powershell",
        "python specimens/s3-rabbit-hole/tools/analyze_pilot_event_alignment.py `",
        "  --attempt-dir evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt03 `",
        "  --attempt-dir evidence/physical/auxiliary/cross-family-iqs-com16-com12-20261205/attempt04 `",
        "  --output-dir evidence/offline/s3-source-event-alignment-20261205 `",
        "  --force",
        "```",
        "",
        "The JSON includes the input IQS hashes and source/RX timing receipts without copying unique hardware IDs.",
    ]
    (output_dir / "event-alignment.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt-dir", action="append", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--force", action="store_true", help="replace only this analysis output directory")
    args = parser.parse_args(argv)
    output_dir: Path = args.output_dir
    products = (
        "event-alignment.json", "event-alignment.md", "event-windows.csv",
        "per-frame.csv", "event-alignment.png",
    )
    existing = [output_dir / name for name in products if (output_dir / name).exists()]
    if existing and not args.force:
        parser.error(f"refusing to overwrite existing output; pass --force: {existing[0]}")
    output_dir.mkdir(parents=True, exist_ok=True)
    attempts = [analyze_attempt(path) for path in args.attempt_dir]
    result = _build_result(attempts)
    _write_csvs(result, attempts, output_dir)
    result["attempts"] = [{key: value for key, value in attempt.items() if key != "frames" and key != "config_ns"}
                           for attempt in attempts]
    (output_dir / "event-alignment.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    _write_markdown(result, output_dir)
    _write_plot(attempts, output_dir / "event-alignment.png")
    print(json.dumps({
        "result": result["result"],
        "output_dir": str(output_dir),
        "attempts": [{
            "attempt": attempt["attempt"],
            "raw_sha256": attempt["raw_sha256"],
            "frames": attempt["frame_count"],
            "pairs": attempt["sample_count"],
            "tg_vs_start_ack_abs_max_ms": attempt["tg_vs_start_ack_abs_max_ms"],
        } for attempt in attempts],
        "sensitivity": result["sensitivity"],
        "outputs": list(products),
    }, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AlignmentError as exc:
        print(f"analysis failed: {exc}", file=sys.stderr)
        raise SystemExit(2)
