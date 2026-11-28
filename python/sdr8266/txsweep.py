"""Validate and summarize a balanced 2.4 GHz ESP8266 receiver-channel sweep."""

from __future__ import annotations

import hashlib
import json
import math
import struct
from datetime import datetime
from pathlib import Path
from typing import Any


_CHANNELS = tuple(range(1, 14))
_SAMPLE_COUNT = 2560
_WINDOW_K = 10
_PATTERN = "four 10 ms gated bursts separated by 10 ms gaps"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read valid JSON receipt: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"receipt must contain a JSON object: {path}")
    return value


def _repo_file(root: Path, base: Path, name: str, context: str) -> Path:
    if not isinstance(name, str) or not name:
        raise ValueError(f"{context}: artifact path is missing")
    path = (base / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{context}: artifact path escapes repository root")
    if not path.is_file():
        raise ValueError(f"{context}: artifact is missing: {path.relative_to(root)}")
    return path


def _verified_capture(root: Path, capture_name: str, channel: int) -> dict[str, Any]:
    capture_path = _repo_file(root, root, capture_name, "capture")
    capture = _json(capture_path)
    label = capture_path.relative_to(root).as_posix()
    if (capture.get("claim_class") != "PHYSICAL" or capture.get("result") != "PASS"
            or capture.get("device_alias") != "Board A"):
        raise ValueError(f"{label}: capture is not a passing Board A physical receipt")
    if (capture.get("channel") != channel or capture.get("window_k") != _WINDOW_K
            or capture.get("requested_samples") != _SAMPLE_COUNT
            or capture.get("received_samples") != _SAMPLE_COUNT):
        raise ValueError(f"{label}: capture channel or acquisition settings do not match")
    stats = capture.get("frame_stats")
    if (not isinstance(stats, dict) or stats.get("crc_errors") != 0
            or stats.get("sequence_gaps") != 0 or stats.get("dropped_samples_estimate") != 0
            or stats.get("dropped_e4_samples_estimate") != 0
            or stats.get("valid") != 80 or stats.get("expected") != 80):
        raise ValueError(f"{label}: capture framing or sample-loss checks failed")

    base = capture_path.parent
    metadata_path = _repo_file(root, base, capture.get("metadata_file"), label)
    metadata = _json(metadata_path)
    if (metadata.get("format") != "complex-f32-le-interleaved-iq"
            or metadata.get("iq_order") != "I,Q"
            or metadata.get("sample_count") != _SAMPLE_COUNT
            or metadata.get("estimator_channel") != channel
            or not isinstance(metadata.get("sample_rate_hz"), (int, float))
            or isinstance(metadata.get("sample_rate_hz"), bool)
            or not math.isfinite(metadata["sample_rate_hz"])
            or metadata["sample_rate_hz"] <= 0
            or metadata.get("gap_count") != 0
            or metadata.get("dropped_samples") != 0
            or metadata.get("crc_errors") != 0
            or metadata.get("sequence_gaps") != 0):
        raise ValueError(f"{label}: capture metadata has a gap, loss, or configuration mismatch")

    complex_path = _repo_file(root, base, capture.get("complex_file"), label)
    complex_bytes = complex_path.read_bytes()
    if len(complex_bytes) != _SAMPLE_COUNT * 8:
        raise ValueError(f"{label}: CF32 artifact length does not match the capture count")
    if any(not math.isfinite(i) or not math.isfinite(q)
           for i, q in struct.iter_unpack("<ff", complex_bytes)):
        raise ValueError(f"{label}: CF32 artifact contains non-finite samples")

    wire_path = _repo_file(root, base, capture.get("raw_wire_file"), label)
    wire_hash = _sha256(wire_path)
    if (wire_hash != capture.get("raw_wire_sha256")
            or wire_hash != metadata.get("wire_sha256")):
        raise ValueError(f"{label}: raw serial wire SHA-256 does not match its receipts")

    e4 = capture.get("e4_series")
    if not isinstance(e4, dict):
        raise ValueError(f"{label}: E4 series receipt is missing")
    if e4.get("sample_count") != 640 or e4.get("sample_stride") != 4:
        raise ValueError(f"{label}: E4 series count or stride does not match the receiver format")
    e4_raw_path = _repo_file(root, base, e4.get("raw_file"), label)
    e4_meta_path = _repo_file(root, base, e4.get("metadata_file"), label)
    if e4_raw_path.stat().st_size != 640 * 4:
        raise ValueError(f"{label}: raw E4 series length does not match its sample count")
    if (_sha256(e4_raw_path) != e4.get("raw_sha256")
            or _sha256(e4_meta_path) != e4.get("metadata_sha256")):
        raise ValueError(f"{label}: raw E4 series hashes do not match their receipts")

    try:
        relative = capture_path.relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError("capture receipt is outside repository root") from exc
    return {
        "capture_receipt": relative,
        "capture_receipt_sha256": _sha256(capture_path),
        "complex_file": complex_path.relative_to(root).as_posix(),
        "complex_sha256": _sha256(complex_path),
        "wire_file": wire_path.relative_to(root).as_posix(),
        "wire_sha256": wire_hash,
        "e4_raw_file": e4_raw_path.relative_to(root).as_posix(),
        "e4_raw_sha256": e4["raw_sha256"],
    }


def _number_list(value: Any, name: str, receipt: str) -> list[float]:
    if not isinstance(value, list) or len(value) != 1:
        raise ValueError(f"{receipt}: {name} must contain exactly one value")
    number = value[0]
    if (isinstance(number, bool) or not isinstance(number, (int, float))
            or not math.isfinite(number) or number <= 0):
        raise ValueError(f"{receipt}: {name} must contain a positive finite value")
    return [float(number)]


def _validate_comparison(root: Path, path: Path) -> dict[str, Any]:
    comparison_path = path if path.is_absolute() else root / path
    comparison_path = comparison_path.resolve()
    if not comparison_path.is_relative_to(root) or not comparison_path.is_file():
        raise ValueError(f"comparison is missing or outside repository root: {path}")
    comparison = _json(comparison_path)
    name = comparison_path.relative_to(root).as_posix()
    if comparison.get("claim_class") != "PHYSICAL":
        raise ValueError(f"{name}: comparison is not marked PHYSICAL")
    if (comparison.get("device_alias") != "Board A"
            or comparison.get("source_device_alias") != "Board B"
            or comparison.get("source_channel") != 1):
        raise ValueError(f"{name}: ESP8266 A/RX and B/TX roles do not match")
    channel = comparison.get("receiver_channel")
    if (not isinstance(channel, int) or isinstance(channel, bool)
            or channel not in _CHANNELS):
        raise ValueError(f"{name}: receiver channel must be in 1..13")
    if (comparison.get("receiver_sample_count") != _SAMPLE_COUNT
            or comparison.get("receiver_window_k") != _WINDOW_K):
        raise ValueError(f"{name}: receiver settings do not match 2560 samples at k=10")
    if comparison.get("receiver_capture_integrity") != "PASS":
        raise ValueError(f"{name}: capture integrity did not pass")
    if comparison.get("source_stops_verified") is not True:
        raise ValueError(f"{name}: transmitter stop was not verified")

    baselines = _number_list(comparison.get("baseline_rms_relative"),
                             "baseline_rms_relative", name)
    actives = _number_list(comparison.get("active_rms_relative"), "active_rms_relative", name)
    ratio = actives[0] / baselines[0]
    reported_ratio = comparison.get("minimum_active_to_max_baseline_ratio")
    if (isinstance(reported_ratio, bool) or not isinstance(reported_ratio, (int, float))
            or not math.isclose(float(reported_ratio), ratio, rel_tol=1e-9, abs_tol=1e-12)):
        raise ValueError(f"{name}: reported ratio does not match the capture values")
    disposition = "PASS" if ratio >= 2.0 else "INCONCLUSIVE"
    if (comparison.get("relative_estimator_rms_contrast") != disposition
            or comparison.get("result") != disposition):
        raise ValueError(f"{name}: contrast disposition does not match the ratio")

    controls = comparison.get("source_controls")
    if not isinstance(controls, list) or len(controls) != 1:
        raise ValueError(f"{name}: expected one transmitter control record")
    control = controls[0]
    if (not isinstance(control, dict) or control.get("stop_verified") is not True
            or control.get("arm_command_sent") is not True
            or control.get("start_command_sent") is not True
            or control.get("start_verified") is not True
            or control.get("stop_command_sent") is not True
            or not str(control.get("arm_response", "")).startswith("TX_ARMED ")
            or not str(control.get("start_response", "")).startswith("TX_STARTING ")
            or not str(control.get("stop_response", "")).startswith("TX_STOPPED ")
            or not isinstance(control.get("final_info"), dict)
            or control["final_info"].get("radio") != "off"
            or control["final_info"].get("shutdown_checks_passed") is not True):
        raise ValueError(f"{name}: final transmitter shutdown is not verified")
    config = control.get("configuration")
    expected_config = {
        "band_scope": "2.4 GHz ISM only",
        "channel": 1,
        "center_frequency_hz": 2_412_000_000,
        "receiver_channel": channel,
        "receiver_sample_count": _SAMPLE_COUNT,
        "receiver_window_k": _WINDOW_K,
        "pattern": _PATTERN,
        "tone_code": 0,
        "ask_code": 63,
        "apwr_input_code": 0,
    }
    if not isinstance(config, dict) or any(config.get(key) != value
                                           for key, value in expected_config.items()):
        raise ValueError(f"{name}: transmitter configuration is outside the fixed test profile")

    baseline_captures = comparison.get("baseline_captures")
    active_captures = comparison.get("active_captures")
    if (not isinstance(baseline_captures, list) or len(baseline_captures) != 1
            or not isinstance(active_captures, list) or len(active_captures) != 1):
        raise ValueError(f"{name}: expected one baseline and one active capture receipt")
    baseline_capture = _verified_capture(root, baseline_captures[0], channel)
    active_capture = _verified_capture(root, active_captures[0], channel)
    created = comparison.get("created_utc")
    if not isinstance(created, str):
        raise ValueError(f"{name}: comparison timestamp is missing")
    try:
        timestamp = datetime.strptime(created, "%Y%m%dT%H%M%SZ")
    except ValueError as exc:
        raise ValueError(f"{name}: comparison timestamp has an invalid format") from exc

    return {
        "comparison_file": name,
        "comparison_sha256": _sha256(comparison_path),
        "created_utc": created,
        "timestamp_sort_key": timestamp.strftime("%Y%m%d%H%M%S"),
        "receiver_channel": channel,
        "baseline_rms_relative": baselines[0],
        "active_rms_relative": actives[0],
        "pairwise_active_to_baseline_ratio": ratio,
        "two_x_pair_screen": disposition,
        "source_stop_verified": True,
        "captures": [baseline_capture, active_capture],
    }


def _validate_post_status(root: Path, status_path: str | Path, alias: str,
                          firmware_name: str, version: str) -> dict[str, Any]:
    resolved = Path(status_path)
    resolved = resolved if resolved.is_absolute() else root / resolved
    resolved = resolved.resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError(f"post-run status receipt is missing or outside repository: {status_path}")
    receipt = _json(resolved)
    label = resolved.relative_to(root).as_posix()
    firmware = receipt.get("firmware")
    if (receipt.get("claim_class") != "PHYSICAL" or receipt.get("result") != "PASS"
            or receipt.get("device_alias") != alias or not isinstance(firmware, dict)
            or firmware.get("chip") != "ESP8266EX" or firmware.get("version") != version
            or firmware.get("firmware") != firmware_name or firmware.get("radio") != "off"):
        raise ValueError(f"{label}: final board identity/radio-off checks do not match")
    if alias == "Board A":
        if (receipt.get("physical_capture_started") is not False
                or receipt.get("rf_stimulus_used") is not False
                or firmware.get("sdk_mode_off_readback") is not True):
            raise ValueError(f"{label}: Board A final receiver status is not radio-off verified")
    else:
        if (receipt.get("radio_off_verified") is not True
                or receipt.get("shutdown_checks_passed") is not True
                or firmware.get("tone_gate_off_readback") is not True
                or firmware.get("pbus_teardown_ok") is not True
                or firmware.get("manual_mode_off_readback") is not True
                or firmware.get("wifi_off_readback") is not True):
            raise ValueError(f"{label}: Board B final transmitter shutdown checks failed")
    return {
        "receipt_file": label,
        "receipt_sha256": _sha256(resolved),
        "device_alias": alias,
        "chip": firmware["chip"],
        "firmware": f"{firmware_name} {version}",
        "radio": "off",
    }


def analyze_tx_channel_sweep(comparison_paths: list[str | Path],
                             board_a_status: str | Path,
                             board_b_status: str | Path,
                             repository_root: str | Path | None = None) -> dict[str, Any]:
    """Validate two reverse-order channel passes and summarize their IQ_EST response.

    A PASS means all physical receipts, framing, source stops and hashes passed
    validation. Receiver selectivity remains INCONCLUSIVE because IQ_EST is an
    uncalibrated windowed estimator, not an RF spectrum or power measurement.
    """
    root = Path(repository_root or Path.cwd()).resolve()
    if len(comparison_paths) != 2 * len(_CHANNELS):
        raise ValueError("the sweep must contain exactly two 13-channel passes")
    comparisons = [_validate_comparison(root, Path(path)) for path in comparison_paths]
    comparisons.sort(key=lambda row: row["timestamp_sort_key"])
    timestamps = [row["timestamp_sort_key"] for row in comparisons]
    if len(set(timestamps)) != len(timestamps):
        raise ValueError("comparison timestamps must be unique for order validation")
    schedule = [row["receiver_channel"] for row in comparisons]
    first_round, second_round = schedule[:13], schedule[13:]
    if sorted(first_round) != list(_CHANNELS):
        raise ValueError("the first pass must visit every receiver channel exactly once")
    if second_round != list(reversed(first_round)):
        raise ValueError("the second pass must use the reverse of the first-pass channel order")
    post_status = [
        _validate_post_status(root, board_a_status, "Board A", "sdr8266-rx-iqest", "0.1.4"),
        _validate_post_status(root, board_b_status, "Board B", "sdr8266-tx-toneburst", "0.1.1"),
    ]

    summaries: dict[str, Any] = {}
    for channel in _CHANNELS:
        rows = [row for row in comparisons if row["receiver_channel"] == channel]
        if len(rows) != 2:
            raise ValueError(f"channel {channel}: expected one pair in each pass")
        baselines = [row["baseline_rms_relative"] for row in rows]
        actives = [row["active_rms_relative"] for row in rows]
        ratios = [row["pairwise_active_to_baseline_ratio"] for row in rows]
        conservative = min(actives) / max(baselines)
        median_ratio = sum(ratios) / len(ratios)
        summaries[str(channel)] = {
            "comparison_count": len(rows),
            "capture_count": 2 * len(rows),
            "pairwise_active_to_baseline_rms_ratios": ratios,
            "median_pairwise_active_to_baseline_ratio": median_ratio,
            "minimum_active_rms_relative": min(actives),
            "maximum_baseline_rms_relative": max(baselines),
            "minimum_active_to_maximum_baseline_ratio": conservative,
            "relative_contrast_db": 20.0 * math.log10(conservative),
            "two_x_conservative_response_screen": (
                "PASS" if conservative >= 2.0 else "INCONCLUSIVE"
            ),
        }

    on_ratio = summaries["1"]["minimum_active_to_maximum_baseline_ratio"]
    off_max_channel = max(_CHANNELS[1:],
                          key=lambda channel: summaries[str(channel)][
                              "minimum_active_to_maximum_baseline_ratio"])
    off_ratio = summaries[str(off_max_channel)]["minimum_active_to_maximum_baseline_ratio"]
    on_vs_off = on_ratio / off_ratio
    qualifying_off_channels = [
        channel for channel in _CHANNELS[1:]
        if summaries[str(channel)]["minimum_active_to_maximum_baseline_ratio"] >= 2.0
    ]
    return {
        "schema": "sdr8266-tx-13-channel-sweep-analysis-v1",
        "claim_class": "DERIVED",
        "result": "PASS",
        "selectivity_disposition": "INCONCLUSIVE",
        "tuning_response_disposition": (
            "PRELIMINARY_ON_CHANNEL_EXCESS" if on_vs_off > 1.0
            else "NO_CLEAR_ON_CHANNEL_EXCESS"
        ),
        "measurement_disposition": (
            "INCONCLUSIVE: uncalibrated IQ_EST response is strongly non-monotonic "
            "across repeated receiver-channel screens; gain/AGC and ambient channel "
            "activity were not controlled, and no independent RF measurement was used"
        ),
        "source_profile": {
            "device_alias": "Board B",
            "firmware": "sdr8266-tx-toneburst 0.1.1",
            "channel": 1,
            "center_frequency_hz": 2_412_000_000,
            "tone_code": 0,
            "ask_code": 63,
            "apwr_input_code": 0,
            "pattern": _PATTERN,
            "band_scope": "2.4 GHz ISM only",
            "all_26_transmitter_stops_verified": True,
        },
        "receiver_profile": {
            "device_alias": "Board A",
            "firmware": "sdr8266-rx-iqest 0.1.4",
            "sample_count_per_capture": _SAMPLE_COUNT,
            "window_k": _WINDOW_K,
            "channels": list(_CHANNELS),
            "pair_count_per_channel": 2,
        },
        "channel_schedule": schedule,
        "comparison_count": len(comparisons),
        "capture_count": sum(len(row["captures"]) for row in comparisons),
        "source_stop_count": len(comparisons),
        "post_run_radio_off_status": post_status,
        "channel_summaries": summaries,
        "source_channel_conservative_ratio": on_ratio,
        "maximum_off_channel": off_max_channel,
        "maximum_off_channel_conservative_ratio": off_ratio,
        "source_to_maximum_off_channel_ratio": on_vs_off,
        "off_channels_with_any_pair_above_2x": qualifying_off_channels,
        "comparison_receipts": comparisons,
        "limitations": [
            "IQ_EST RMS is an uncalibrated dimensionless windowed estimator, not RF voltage or power.",
            "Repeat-to-repeat channel response varied substantially; a two-pair screen does not qualify receiver selectivity or bandwidth.",
            "Receiver gain/AGC and ambient channel activity were not independently controlled.",
            "ASK 63 and APWR input code 0 are undocumented; no calibrated TX power, spectrum, EIRP, occupied bandwidth, or compliance result exists.",
            "The raw 0x600005E4 E4 register values are not calibrated RF level measurements.",
        ],
    }
