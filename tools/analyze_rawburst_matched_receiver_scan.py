#!/usr/bin/env python3
"""Validate and analyze matched rawburst receiver captures with source-off controls."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any
import zlib

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(1, str(ROOT / "tools"))

from sdr8266.rawburst_offset import (
    _load_capture,
    analyze_receiver_lo_offset_scan,
    estimate_phase_slope,
)
from run_rawburst_matched_receiver_scan import build_schedule, verify_registered_inputs

OFFSETS = (-12, -9, -6, -3, 0, 3, 6)
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
EXPECTED_RECEIVERS = {"A": "Board A", "C": "Board C"}
PROFILE = {"firmware": "sdr8266-rawburst", "version": "0.1.5",
           "chip": "ESP8266EX", "cpu_mhz": 160, "flash_bytes": 4_194_304,
           "serial_baud": 460800, "serial_format": "8N1"}
MINIMUM_COHERENCE = 0.8
MINIMUM_R_SQUARED = 0.95


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _resolve(path_value: str, run_dir: Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        return path.resolve()
    repo_path = (ROOT / path).resolve()
    if repo_path.is_file():
        return repo_path
    return (run_dir / path).resolve()


def _read_hashed(path_value: str, expected_hash: str, run_dir: Path) -> tuple[Path, dict[str, Any]]:
    path = _resolve(path_value, run_dir)
    if not path.is_file() or _sha256(path) != expected_hash:
        raise ValueError(f"missing or changed evidence file: {path_value}")
    return path, json.loads(path.read_text(encoding="utf-8"))


def _validate_source_status(path_value: str, expected_hash: str, run_dir: Path) -> dict[str, Any]:
    _path, receipt = _read_hashed(path_value, expected_hash, run_dir)
    firmware = receipt.get("firmware") or {}
    required = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
        "radio": "off", "center_mhz": 0, "channel": 0,
        "tx_pll_offset_units": 0, "tone_gate_off_readback": True,
        "pbus_teardown_ok": True, "manual_mode_off_readback": True,
        "wifi_off_readback": True, "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
    }
    if (receipt.get("result") != "PASS" or receipt.get("action") != "status" or
            receipt.get("radio_off_verified") is not True or
            receipt.get("shutdown_checks_passed") is not True or
            any(firmware.get(key) != value for key, value in required.items())):
        raise ValueError(f"source status evidence is not a safe-off TX 0.1.18 receipt: {path_value}")
    return receipt


def _fit_group_medians(values: dict[int, list[float]]) -> dict[str, Any] | None:
    if set(values) != set(OFFSETS) or any(len(values[offset]) != 2 for offset in OFFSETS):
        return None
    medians = np.asarray([np.median(values[offset]) for offset in OFFSETS], dtype=np.float64)
    x = np.asarray(OFFSETS, dtype=np.float64)
    slope, intercept = np.polyfit(x, medians, 1)
    residuals = medians - (slope * x + intercept)
    total = float(np.sum((medians - np.mean(medians)) ** 2))
    r_squared = 1.0 - float(np.sum(residuals ** 2)) / total if total > 0 else None
    return {
        "offset_units": list(OFFSETS),
        "group_median_phase_slope_cycles_per_sample": medians.tolist(),
        "slope_cycles_per_sample_per_unit": float(slope),
        "intercept_cycles_per_sample": float(intercept),
        "r_squared": r_squared,
        "monotonic_increasing": bool(np.all(np.diff(medians) > 0)),
        "monotonic_decreasing": bool(np.all(np.diff(medians) < 0)),
    }


def _active_gate(analysis: dict[str, Any]) -> bool:
    fit = analysis.get("offset_fit") or {}
    coherences = [row.get("lag1_coherence") for row in analysis.get("captures", [])]
    return bool(
        len(coherences) == 14 and all(isinstance(value, (int, float)) and
                                      value >= MINIMUM_COHERENCE for value in coherences)
        and (fit.get("monotonic_increasing") is True or
             fit.get("monotonic_decreasing") is True)
        and isinstance(fit.get("r_squared"), (int, float))
        and fit["r_squared"] >= MINIMUM_R_SQUARED
    )


def analyze_run(run_order_path: Path, output_path: Path) -> dict[str, Any]:
    run_order_path = Path(run_order_path).resolve()
    output_path = Path(output_path).resolve()
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite analysis receipt: {output_path}")
    run_dir = run_order_path.parent
    run_order = json.loads(run_order_path.read_text(encoding="utf-8"))
    if (run_order.get("schema") != "sdr8266-matched-rawburst-receiver-run-order/1" or
            run_order.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS"):
        raise ValueError("run order is incomplete or has the wrong schema")

    prereg_path, prereg = _read_hashed(
        run_order["preregistration"], run_order["preregistration_sha256"], run_dir)
    if (prereg.get("schema") !=
            "sdr8266-matched-rawburst-receiver-source-attribution-preregistration/1" or
            prereg.get("result") != "FROZEN; NOT EXECUTED"):
        raise ValueError("frozen preregistration is absent or no longer matches the run")
    verify_registered_inputs(prereg)
    method = prereg.get("method") or {}
    if (method.get("receiver_pll_offset_units_requested") != 12 or
            method.get("source_offsets_units") != list(OFFSETS) or
            method.get("sample_count_per_capture") != 2048 or
            method.get("sample_rate_hz_replay_assumption") != SAMPLE_RATE_ASSUMPTION_HZ or
            method.get("repetitions_per_tx_offset") != 2):
        raise ValueError("frozen analysis method does not match the registered receiver profile")
    expected_schedule = build_schedule(method.get("replicate_offset_order_units", []))
    if prereg.get("schedule") != expected_schedule:
        raise ValueError("frozen explicit capture order differs from its offset-order method")
    identity_path, identity = _read_hashed(
        run_order["identity_preflight"], run_order["identity_preflight_sha256"], run_dir)
    postflight_path, postflight = _read_hashed(
        run_order["postflight"], run_order["postflight_sha256"], run_dir)
    registered_profile = run_order.get("receiver_profile") or {}
    if (registered_profile.get("firmware") != PROFILE["firmware"] or
            registered_profile.get("version") != PROFILE["version"] or
            registered_profile.get("cpu_mhz") != PROFILE["cpu_mhz"] or
            registered_profile.get("serial_baud") != PROFILE["serial_baud"] or
            registered_profile.get("serial_format") != PROFILE["serial_format"] or
            registered_profile.get("receiver_pll_offset_units_requested") != 12 or
            registered_profile.get("sample_count") != 2048 or
            registered_profile.get("sample_rate_hz_user_assumption") != SAMPLE_RATE_ASSUMPTION_HZ or
            registered_profile.get("sample_rate_is_physical_measurement") is not False):
        raise ValueError("run profile does not match the frozen capture settings")
    for key, alias in EXPECTED_RECEIVERS.items():
        pre = identity.get("receivers", {}).get(key, {})
        post = postflight.get("receivers", {}).get(key, {})
        if (pre.get("alias") != alias or post.get("alias") != alias or
                any(pre.get(name) != value for name, value in PROFILE.items()) or
                any(post.get(name) != value for name, value in PROFILE.items()) or
                pre.get("radio") != "off" or post.get("radio") != "off"):
            raise ValueError(f"{alias} matched-profile preflight or postflight failed")
    if (postflight.get("source", {}).get("radio_off_verified") is not True or
            postflight.get("source", {}).get("shutdown_checks_passed") is not True):
        raise ValueError("Board B final source-off check did not pass")

    scheduled = run_order.get("scheduled_captures") or []
    entries = run_order.get("captures") or []
    expected_count = 2 * len(EXPECTED_RECEIVERS) * 2 * len(OFFSETS)
    if (len(scheduled) != expected_count or len(entries) != expected_count or
            scheduled != expected_schedule):
        raise ValueError(f"run must contain exactly {expected_count} scheduled and completed captures")
    pairs: dict[tuple[str, int, int], dict[str, dict[str, Any]]] = {}
    receipt_paths: dict[str, list[Path]] = {"A": [], "C": []}
    capture_rows: dict[str, list[dict[str, Any]]] = {"A": [], "C": []}
    for index, (plan, entry) in enumerate(zip(scheduled, entries), start=1):
        for field in ("sequence_index", "replicate", "receiver", "tx_offset_label_units",
                      "condition", "source_pll_offset_units_requested",
                      "receiver_pll_offset_units_requested"):
            if entry.get(field) != plan.get(field):
                raise ValueError(f"run entry {index} differs from the frozen schedule at {field}")
        if (entry.get("sequence_index") != index or entry.get("result") != "PASS" or
                entry.get("receiver") not in EXPECTED_RECEIVERS):
            raise ValueError(f"capture entry {index} is incomplete or out of sequence")
        condition = str(entry.get("condition"))
        if condition not in {"source_on", "source_off"}:
            raise ValueError(f"capture entry {index} has an invalid source condition")
        _validate_source_status(entry["source_status_preflight"],
                                entry["source_status_preflight_sha256"], run_dir)
        _validate_source_status(entry["source_status_postflight"],
                                entry["source_status_postflight_sha256"], run_dir)
        receipt_path, _status = _read_hashed(
            entry["capture_receipt_file"], entry["capture_receipt_sha256"], run_dir)
        payload_path = _resolve(entry["payload_file"], run_dir)
        if not payload_path.is_file() or _sha256(payload_path) != entry.get("payload_sha256"):
            raise ValueError(f"capture payload changed: {entry['payload_file']}")
        actual_crc = f"{zlib.crc32(payload_path.read_bytes()) & 0xffffffff:08X}"
        loaded = _load_capture(receipt_path, allow_source_off_control=(condition == "source_off"))[0]
        receipt = loaded["receipt"]
        device = receipt.get("device") or {}
        if (device.get("firmware") != PROFILE["firmware"] or
                device.get("version") != PROFILE["version"] or
                device.get("chip") != PROFILE["chip"] or
                device.get("cpu_mhz") != PROFILE["cpu_mhz"] or
                device.get("flash_bytes") != PROFILE["flash_bytes"] or
                device.get("capture_map_safe") is not True or
                receipt.get("serial_baud") != PROFILE["serial_baud"] or
                receipt.get("serial_format") != PROFILE["serial_format"] or
                receipt.get("sample_count") != 2048 or
                receipt.get("received_sample_count") != 2048 or
                receipt.get("sample_rate_hz_user_supplied") != SAMPLE_RATE_ASSUMPTION_HZ or
                receipt.get("receiver_pll_offset_units_requested") != 12):
            raise ValueError(f"capture profile mismatch: {entry['capture_receipt_file']}")
        integrity = receipt.get("capture_integrity_gates") or {}
        if (any(integrity.get(key) is not True for key in (
                "firmware_success_path", "crc32_match", "exact_sample_count",
                "outside_buffer_zero", "guard_zero",
                "target_unwritten_and_overrun_error_gates_passed", "radio_off")) or
                receipt.get("payload_crc32_expected") != receipt.get("payload_crc32_actual") or
                receipt.get("payload_crc32_actual") != actual_crc or
                receipt.get("capture_end_checks") != {
                    "changed": 2048, "outside": 0, "guard": 0, "radio_off": 1}):
            raise ValueError(f"capture integrity receipt failed: {entry['capture_receipt_file']}")
        if condition == "source_on":
            if (receipt.get("source_off_control") is not False or
                    receipt.get("source_pll_offset_units_requested") !=
                    entry.get("tx_offset_label_units")):
                raise ValueError(f"source-on receipt is mismatched: {entry['capture_receipt_file']}")
        elif (receipt.get("source_off_control") is not True or
              receipt.get("source_pll_offset_units_requested") != 0 or
              receipt.get("source_rf_stimulus_commanded_by_capture_host") is not False):
            raise ValueError(f"source-off control receipt is mismatched: {entry['capture_receipt_file']}")

        receiver = str(entry["receiver"])
        replicate = int(entry["replicate"])
        tx_label = int(entry["tx_offset_label_units"])
        pair_key = (receiver, replicate, tx_label)
        pair = pairs.setdefault(pair_key, {})
        if condition in pair:
            raise ValueError(f"duplicate {condition} capture for pair {pair_key}")
        pair[condition] = {"loaded": loaded, "entry": entry,
                           "estimate": estimate_phase_slope(loaded["iq"])}
        capture_rows[receiver].append({
            "sequence_index": index, "replicate": replicate,
            "receiver": receiver, "condition": condition,
            "tx_offset_label_units": tx_label,
            "capture_receipt_file": entry["capture_receipt_file"],
            "payload_sha256": entry["payload_sha256"],
            **pair[condition]["estimate"],
        })
        if condition == "source_on":
            receipt_paths[receiver].append(receipt_path)

    if len(pairs) != len(EXPECTED_RECEIVERS) * 2 * len(OFFSETS) or any(
            set(pair) != {"source_on", "source_off"} for pair in pairs.values()):
        raise ValueError("source-on/off pairs are incomplete")

    receiver_results: dict[str, Any] = {}
    for receiver, alias in EXPECTED_RECEIVERS.items():
        active = analyze_receiver_lo_offset_scan(
            receipt_paths[receiver], SAMPLE_RATE_ASSUMPTION_HZ,
            expected_receiver_offset_units=12,
            expected_source_offsets_units=OFFSETS,
            minimum_repeats=2,
            minimum_absolute_relative_offset_units=6)
        off_values: dict[int, list[float]] = {offset: [] for offset in OFFSETS}
        paired_deltas: dict[int, list[float]] = {offset: [] for offset in OFFSETS}
        off_coherences: list[float] = []
        for (unit, _replicate, offset), pair in pairs.items():
            if unit != receiver:
                continue
            on_est = pair["source_on"]["estimate"]
            off_est = pair["source_off"]["estimate"]
            off_values[offset].append(float(off_est["phase_slope_cycles_per_sample"]))
            off_coherences.append(float(off_est["lag1_coherence"]))
            paired_deltas[offset].append(
                float(on_est["phase_slope_cycles_per_sample"]) -
                float(off_est["phase_slope_cycles_per_sample"]))
        off_fit = _fit_group_medians(off_values)
        delta_fit = _fit_group_medians(paired_deltas)
        active_fit = active.get("offset_fit") or {}
        active_direction = ("increasing" if active_fit.get("monotonic_increasing") else
                            "decreasing" if active_fit.get("monotonic_decreasing") else None)
        off_monotonic = bool(off_fit and (off_fit["monotonic_increasing"] or
                                         off_fit["monotonic_decreasing"]))
        delta_same_direction = bool(
            delta_fit and active_direction and
            delta_fit[f"monotonic_{active_direction}"] is True)
        off_gate_pass = bool(
            off_fit and min(off_coherences) >= MINIMUM_COHERENCE and
            off_monotonic and
            isinstance(off_fit["r_squared"], (int, float)) and
            off_fit["r_squared"] >= MINIMUM_R_SQUARED)
        delta_gate_pass = bool(
            delta_same_direction and
            isinstance(delta_fit["r_squared"], (int, float)) and
            delta_fit["r_squared"] >= MINIMUM_R_SQUARED)
        active_gate_pass = _active_gate(active)
        source_attribution = ("PASS" if active_gate_pass and delta_gate_pass and not off_gate_pass
                              else "INCONCLUSIVE")
        receiver_results[receiver] = {
            "alias": alias,
            "active_response_result": "PASS" if active_gate_pass else "FAIL",
            "active_analysis": active,
            "source_off_sham_control": {
                "capture_count": len(off_coherences),
                "minimum_lag1_coherence": min(off_coherences),
                "offset_labels_are_sham": True,
                "fit": off_fit,
                "same_response_gate_passed": off_gate_pass,
            },
            "paired_active_minus_off_control": {
                "pairs_per_offset": 2,
                "group_median_delta_fit": delta_fit,
                "same_monotonic_fit_gate_passed": delta_gate_pass,
            },
            "source_attribution_result": source_attribution,
            "captures": capture_rows[receiver],
        }

    dispositions = [receiver_results[key]["source_attribution_result"] for key in ("A", "C")]
    matched_replication = "PASS" if all(value == "PASS" for value in dispositions) else "INCONCLUSIVE"
    results = {
        "schema": "sdr8266-matched-rawburst-receiver-analysis/1",
        "mission": "SDR8266-RX-001 / SDR8266-TX-001",
        "claim_class": "PHYSICAL-DERIVED",
        "result": matched_replication,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "run_order": _portable_run_path(run_order_path),
        "run_order_sha256": _sha256(run_order_path),
        "preregistration": _portable_run_path(prereg_path),
        "identity_preflight": _portable_run_path(identity_path),
        "postflight": _portable_run_path(postflight_path),
        "analysis_thresholds": {
            "minimum_repeats_per_tx_offset": 2,
            "minimum_lag1_coherence": MINIMUM_COHERENCE,
            "minimum_group_median_r_squared": MINIMUM_R_SQUARED,
            "source_off_control_must_not_pass_active_gate": True,
            "active_and_paired_delta_must_be_strictly_monotonic_in_same_orientation": True,
        },
        "receivers": receiver_results,
        "matched_receiver_replication": {
            "result": matched_replication,
            "units": ["Board A", "Board C"],
            "matched_profile": PROFILE,
            "profile_image_sha256_written": prereg["artifacts"]["matched_receiver"]["image_sha256"],
            "image_hash_is_device_readback": False,
            "slope_difference_is_calibrated": False,
        },
        "interpretation_limits": [
            "The phase-domain metric is relative to requested source PLL settings; neither TX nor RX PLL has hardware readback.",
            "40 MS/s is an explicit replay assumption, not a measured RF sampling rate.",
            "Board-to-board replication does not establish absolute frequency, RF output, power, sensitivity, bandwidth, spectrum, EIRP, or compliance.",
            "The bounded peer source used the fixed 2412 MHz profile with uncalibrated ASK/APWR settings.",
            "Finite CAP20 snapshots do not establish continuity between captures or decode third-party traffic.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return results


def _portable_run_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = analyze_run(args.run_order, args.output)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps({"result": report["result"], "output": str(args.output)}, indent=2))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
