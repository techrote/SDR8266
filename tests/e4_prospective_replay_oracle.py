#!/usr/bin/env python3
"""Independent Python replay oracle for a completed prospective E4 holdout."""

from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import math
import re
import struct
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _mean(values: list[float]) -> float:
    return math.fsum(values) / len(values)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _crc8(values: list[int]) -> int:
    value = 0
    for byte in values:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ 0x07) & 0xFF if value & 0x80 else (value << 1) & 0xFF
    return value


def _fitted_levels(samples: list[float], fit: dict[str, Any]) -> list[float]:
    prefix = [0.0]
    for value in samples:
        prefix.append(prefix[-1] + value)

    def integral(position: float) -> float:
        index = math.floor(position)
        if index < len(samples):
            return prefix[index] + (position - index) * samples[index]
        return prefix[index]

    start = int(fit["start_sample"])
    period = float(fit["period_samples"])
    aperture = 0.6
    levels = []
    for symbol in range(40):
        low = start + (symbol + (1.0 - aperture) / 2.0) * period
        high = low + aperture * period
        levels.append((integral(high) - integral(low)) / (high - low))
    return levels


def _decode_frame(levels: list[float], threshold: float, mark_minus_space: float) -> tuple[str, bool]:
    bits = [int((value - threshold) / mark_minus_space > 0.0) for value in levels]
    output = []
    for offset in range(0, 40, 8):
        byte = 0
        for bit in bits[offset : offset + 8]:
            byte = (byte << 1) | bit
        output.append(byte)
    return "".join(f"{value:02x}" for value in output), _crc8(output[1:4]) == output[4]


def _raw_summary(samples: list[float]) -> dict[str, Any]:
    maximum = max((abs(value) for value in samples), default=0.0)
    rms = 0.0 if maximum == 0.0 else maximum * math.sqrt(
        _mean([(value / maximum) ** 2 for value in samples])
    )
    return {
        "count": len(samples),
        "mean": _mean(samples),
        "median": _median(samples),
        "rms": rms,
        "scale": "unsigned raw E4 register values; uncalibrated",
    }


def _pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None
    left_mean = _mean(left)
    right_mean = _mean(right)
    xx = yy = xy = 0.0
    for a, b in zip(left, right):
        x = a - left_mean
        y = b - right_mean
        xx += x * x
        yy += y * y
        xy += x * y
    denominator = math.sqrt(xx * yy)
    return max(-1.0, min(1.0, xy / denominator)) if denominator else None


def _check_close(actual: Any, expected: Any, tolerance: float, label: str) -> float:
    if not isinstance(actual, (int, float)) or isinstance(actual, bool) or not math.isfinite(actual):
        raise RuntimeError(f"{label}: result is not finite numeric")
    if not isinstance(expected, (int, float)) or isinstance(expected, bool) or not math.isfinite(expected):
        raise RuntimeError(f"{label}: oracle value is not finite numeric")
    difference = abs(float(actual) - float(expected))
    if difference > tolerance:
        raise RuntimeError(f"{label}: difference {difference:.12g} exceeds {tolerance:.12g}")
    return difference


def _equal(actual: Any, expected: Any, label: str) -> None:
    if actual != expected:
        raise RuntimeError(f"{label}: {actual!r} != {expected!r}")


def _check_tx_off(state: dict[str, Any], label: str, *, version: str = "0.1.16") -> dict[str, Any]:
    """Validate either a TX INFO object or the host's pinned status wrapper."""
    expected = {
        "chip": "ESP8266EX",
        "firmware": "sdr8266-tx-fixed-2412",
        "version": version,
        "radio": "off",
        "tx_window_ms": 0,
        "tone_gate_off_readback": True,
        "tx_clock_disable_issued": True,
        "tx_clock_readback": False,
        "manual_mode_off_readback": True,
        "pbus_teardown_ok": True,
        "wifi_off_readback": True,
        "shutdown_checks_passed": True,
    }
    firmware = state.get("firmware") if isinstance(state.get("firmware"), dict) else state
    if firmware is not state:
        for field, value in {
            "claim_class": "PHYSICAL",
            "result": "PASS",
            "device_alias": "Board B",
            "radio_off_verified": True,
            "shutdown_checks_passed": True,
            "tx_clock_readback_available": False,
        }.items():
            _equal(state.get(field), value, f"TX off receipt {label} {field}")
    for field, value in expected.items():
        _equal(firmware.get(field), value, f"TX off state {label} {field}")
    return firmware


def _check_active_control(capture: dict[str, Any], planned: dict[str, Any]) -> None:
    control = capture.get("transmission_control") or {}
    config = control.get("configuration") or {}
    final_info = control.get("final_info") or {}
    expected_frame = {0: "55d301a5f5", 1: "55d3023c0c", 2: "55d3039646"}[planned["profile"]]
    _equal(control.get("device_alias"), "Board B", "active source device")
    _equal(config.get("frame_profile_id"), planned["profile"], "active profile id")
    _equal(config.get("frame_hex", "").lower(), expected_frame, "active source frame")
    _equal(config.get("center_frequency_hz"), 2412000000, "active center frequency")
    _equal(config.get("apwr_code"), 32, "active power code")
    _equal(config.get("frame_modulation"), "ASK", "active modulation")
    _equal(config.get("ask_mark"), 32, "active mark level")
    _equal(config.get("ask_space"), 63, "active space level")
    _equal(config.get("tone_code"), 0, "active tone code")
    _equal(config.get("space_is_attenuated_carrier"), True, "active space gate")
    _equal(config.get("symbol_rate_bps"), 33.333333333333336, "active symbol rate")
    _equal(config.get("frame_duration_s"), 1.2, "active frame duration")
    _equal(config.get("hard_gate_deadline_ms"), 1400, "active hard gate")
    for field in ("start_command_sent", "start_verified", "frame_complete_verified", "stop_verified"):
        _equal(control.get(field), True, f"active source {field}")
    if control.get("estop_command_sent") is True:
        raise RuntimeError("unexpected emergency stop in the planned one-frame active row")
    _check_tx_off(control.get("firmware") or {}, planned["capture_id"] + " pre-arm TX INFO")
    _check_tx_off(final_info, planned["capture_id"] + " final TX INFO")


def _exact_source_state_randomization(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    by_profile: dict[int, list[dict[str, Any]]] = {0: [], 1: [], 2: []}
    for pair in pairs:
        by_profile[pair["profile"]].append(pair)
    if any(len(by_profile[profile]) != 6 for profile in (0, 1, 2)):
        raise RuntimeError("expected six matched pairs per profile")
    for values in by_profile.values():
        values.sort(key=lambda row: row["block"])
    observed = _mean([pair["active_score"] - pair["off_score"] for pair in pairs])
    choices = list(itertools.combinations(range(6), 3))
    at_least = 0
    assignments = 0
    for selected0, selected1, selected2 in itertools.product(choices, repeat=3):
        selected_by_profile = (set(selected0), set(selected1), set(selected2))
        total = 0.0
        for profile in (0, 1, 2):
            for index, pair in enumerate(by_profile[profile]):
                difference = pair["first_score"] - pair["second_score"]
                total += difference if index in selected_by_profile[profile] else -difference
        if total / 18.0 >= observed - 1e-12:
            at_least += 1
        assignments += 1
    if assignments != 8000:
        raise RuntimeError("exact randomization enumeration did not produce 8,000 assignments")
    return {
        "statistic_mean_active_minus_off": observed,
        "assignments": assignments,
        "p_value_one_sided": at_least / assignments,
    }


def _profile_margin(correlations: dict[str, Any], profile: int, label: str) -> float:
    scores = []
    for candidate in (0, 1, 2):
        value = correlations.get(str(candidate), correlations.get(candidate))
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise RuntimeError(f"{label}: profile {candidate} correlation is not finite")
        scores.append(float(value))
    return scores[profile] - max(scores[candidate] for candidate in (0, 1, 2) if candidate != profile)


def _exact_profile_order_randomization(
    pairs: list[dict[str, Any]], plan: dict[str, Any]
) -> dict[str, Any]:
    """Independently enumerate the 6! frozen block-order assignments."""
    by_cell: dict[tuple[int, int], dict[str, Any]] = {}
    for pair in pairs:
        cell = (pair["block"], pair["pair_index_in_block"])
        if cell in by_cell:
            raise RuntimeError(f"duplicate block/slot pair {cell}")
        by_cell[cell] = pair
    if len(pairs) != 18 or len(by_cell) != 18 or any(
        (block, slot) not in by_cell for block in range(1, 7) for slot in range(1, 4)
    ):
        raise RuntimeError("primary randomization requires one complete matched pair in every block/slot")

    observed_order = [
        [int(value) for value in row["profile_order"]]
        for row in plan["design"]["profile_order_by_block"]
    ]
    all_orders = list(itertools.permutations((0, 1, 2)))
    if len(observed_order) != 6 or sorted(tuple(row) for row in observed_order) != sorted(all_orders):
        raise RuntimeError("plan must assign each of the six profile orders once across its six blocks")

    def statistics(orders: tuple[tuple[int, ...], ...] | list[list[int]]) -> tuple[float, float, float]:
        active_margins = []
        off_margins = []
        for block_index, order in enumerate(orders, start=1):
            for slot, assigned_profile in enumerate(order, start=1):
                pair = by_cell[(block_index, slot)]
                active = _profile_margin(
                    pair["active_correlations_by_profile"], assigned_profile,
                    f"block {block_index} slot {slot} active",
                )
                off = _profile_margin(
                    pair["off_correlations_by_profile"], assigned_profile,
                    f"block {block_index} slot {slot} off",
                )
                active_margins.append(active)
                off_margins.append(off)
        active_mean = _mean(active_margins)
        off_mean = _mean(off_margins)
        return active_mean, off_mean, active_mean - off_mean

    observed_active, observed_off, observed_difference = statistics(observed_order)
    at_least_active = 0
    at_least_difference = 0
    assignments = 0
    for candidate in itertools.permutations(all_orders):
        candidate_active, _candidate_off, candidate_difference = statistics(candidate)
        if candidate_active >= observed_active - 1e-12:
            at_least_active += 1
        if candidate_difference >= observed_difference - 1e-12:
            at_least_difference += 1
        assignments += 1
    if assignments != 720:
        raise RuntimeError("exact profile-order enumeration did not produce 720 assignments")
    return {
        "statistic_mean_active_profile_margin": observed_active,
        "statistic_mean_off_profile_margin": observed_off,
        "statistic_mean_active_minus_off_profile_margin": observed_difference,
        "assignments": assignments,
        "p_value_active_profile_margin_one_sided": at_least_active / assignments,
        "p_value_one_sided": at_least_difference / assignments,
    }


def _pinned_json(schedule_oracle: Any, root: Path, ref: dict[str, Any], label: str) -> tuple[bytes, dict[str, Any]]:
    if not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
        raise RuntimeError(f"{label}: missing evidence path")
    digest = ref.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
        raise RuntimeError(f"{label}: missing valid SHA-256")
    payload = schedule_oracle.read_pinned(root, ref["path"], digest)
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{label}: not valid UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise RuntimeError(f"{label}: JSON root must be an object")
    return payload, value


def _utc_ms(value: Any, label: str) -> float:
    if not isinstance(value, str):
        raise RuntimeError(f"{label}: timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise RuntimeError(f"{label}: invalid ISO timestamp") from error
    if parsed.tzinfo is None:
        raise RuntimeError(f"{label}: timestamp lacks a timezone")
    return parsed.timestamp() * 1000.0


RESTORE_PROFILES = {
    "Board A": ("sdr8266-rawburst", "0.1.3", "9c34a60dd57009aaa8c948d1094d5523ec91188379c26b9f72530b59f8816fde"),
    "Board B": ("sdr8266-tx-fixed-2412", "0.1.18", "b09cf8ea83371d79746ee87e174fbe67f44f33d3c161a09ebb7f877424f93a2c"),
    "Board C": ("sdr8266-rawburst", "0.1.5", "85c2ce0f63ef987f166d15f0ad54d064a0338f2d3078bea87aeb579a9af59cbf"),
}
TARGET_IMAGES = {
    "receiver": "981086e380bd114d418414f664a13cd4823f0eb6e4da7291969aff467bfa7359",
    "source": "5ec14e3c03b3745c8fff81f26b3efcbf390b3797caa23899c06c82df83c69b34",
}


def _validate_session(
    schedule_oracle: Any, synthesis_root: Path, manifest: dict[str, Any], plan_hash: str
) -> tuple[float, float]:
    session = manifest.get("session")
    if not isinstance(session, dict):
        raise RuntimeError("manifest lacks session identity and restoration evidence")
    for field, expected in {
        "receiver_board": "Board A",
        "source_board": "Board B",
        "idle_board": "Board C",
        "identities_verified": True,
        "preflight_all_radios_off": True,
        "postrun_all_radios_off": True,
        "original_images_restored_and_read_back": True,
    }.items():
        _equal(session.get(field), expected, "session " + field)
    geometry = session.get("geometry") or {}
    for field, expected in {
        "antenna_center_spacing_cm": 31,
        "pcb_edge_gap_cm": 29,
        "antenna_traces_same_direction": True,
        "boards_face": "down",
        "surface": "artexed gypsum board ceiling",
        "steel_rail_below_cm_approximately": 20,
        "nearby_power_cable": "operator reports close and parallel to the antenna line, supplying a couple of amps; clearance and parallel length not measured",
        "receiver_position": "left of middle source by one antenna-centre interval",
    }.items():
        _equal(geometry.get(field), expected, "session geometry " + field)
    _equal(geometry.get("station_aliases"), {"left": "Board A", "middle": "Board B", "right": "Board C"}, "session station aliases")
    if not isinstance(geometry.get("cable_route"), str) or not geometry["cable_route"].strip():
        raise RuntimeError("session geometry cable route is not recorded")
    firmware = session.get("firmware") or {}
    for field, expected in {
        "receiver": "sdr8266-rx-iqest 0.1.10",
        "source": "sdr8266-tx-fixed-2412 0.1.16",
        "idle_board_radio_off": True,
        "receiver_image_sha256": TARGET_IMAGES["receiver"],
        "source_image_sha256": TARGET_IMAGES["source"],
        "receiver_original_image_sha256": RESTORE_PROFILES["Board A"][2],
        "source_original_image_sha256": RESTORE_PROFILES["Board B"][2],
        "idle_image_sha256": RESTORE_PROFILES["Board C"][2],
        "idle_original_image_sha256": RESTORE_PROFILES["Board C"][2],
    }.items():
        _equal(firmware.get(field), expected, "session firmware " + field)

    receipt_times = []
    receipts = {}
    for key, phase in (("preflight_receipt", "preflight"), ("postrun_receipt", "postrun")):
        _, receipt = _pinned_json(schedule_oracle, synthesis_root, session.get(key), key)
        if receipt.get("schema") != "sdr8266-e4-holdout-device-state-v1" or receipt.get("claim_class") != "PHYSICAL" \
                or receipt.get("result") != "PASS" or receipt.get("phase") != phase \
                or str(receipt.get("plan_sha256", "")).lower() != plan_hash.lower():
            raise RuntimeError(f"{key}: receipt is not a passing, plan-bound {phase} device state")
        receipt_times.append(_utc_ms(receipt.get("created_utc"), key))
        boards = receipt.get("boards")
        if not isinstance(boards, dict):
            raise RuntimeError(f"{key}: board inventory is missing")
        for alias, (expected_firmware, expected_version, expected_hash) in RESTORE_PROFILES.items():
            board = boards.get(alias) or {}
            for field, expected in {
                "device_alias": alias,
                "chip": "ESP8266EX",
                "flash_bytes": 4194304,
                "firmware": expected_firmware,
                "version": expected_version,
                "app_image_sha256": expected_hash,
                "radio": "off",
            }.items():
                _equal(board.get(field), expected, f"{key} {alias} {field}")
            if alias == "Board B":
                _check_tx_off(board.get("tx_status") or {}, f"{key} Board B restored TX status", version="0.1.18")
        receipts[phase] = receipt
    if receipt_times[1] <= receipt_times[0]:
        raise RuntimeError("postrun receipt does not follow preflight receipt")
    for alias in RESTORE_PROFILES:
        before = receipts["preflight"]["boards"][alias]
        after = receipts["postrun"]["boards"][alias]
        for field in ("app_image_sha256", "firmware", "version"):
            _equal(after.get(field), before.get(field), f"restored {alias} {field}")

    for key, alias, firmware_name, version, target_hash in (
        ("receiver_install_receipt", "Board A", "sdr8266-rx-iqest", "0.1.10", TARGET_IMAGES["receiver"]),
        ("source_install_receipt", "Board B", "sdr8266-tx-fixed-2412", "0.1.16", TARGET_IMAGES["source"]),
    ):
        _, receipt = _pinned_json(schedule_oracle, synthesis_root, session.get(key), key)
        original_hash = RESTORE_PROFILES[alias][2]
        for field, expected in {
            "schema": "sdr8266-e4-holdout-install-v1",
            "claim_class": "PHYSICAL",
            "result": "PASS",
            "plan_sha256": plan_hash,
            "device_alias": alias,
            "chip": "ESP8266EX",
            "firmware": firmware_name,
            "version": version,
            "write_result": "PASS",
            "readback_verified": True,
            "target_image_sha256": target_hash,
            "readback_image_sha256": target_hash,
            "original_app_image_sha256": original_hash,
        }.items():
            actual = receipt.get(field)
            if field.endswith("sha256") or field == "plan_sha256":
                _equal(str(actual or "").lower(), expected.lower(), f"{key} {field}")
            else:
                _equal(actual, expected, f"{key} {field}")
    return receipt_times[0], receipt_times[1]


def _validate_row_source_state(
    state: dict[str, Any], planned: dict[str, Any], active_control: dict[str, Any] | None
) -> None:
    expected_phase = "post_active" if planned["role"] == "active" else "off_capture"
    for field, expected in {
        "schema": "sdr8266-e4-holdout-row-source-state-v1",
        "claim_class": "PHYSICAL",
        "result": "PASS",
        "device_alias": "Board B",
        "capture_id": planned["capture_id"],
        "sequence": planned["sequence"],
        "role": planned["role"],
        "phase": expected_phase,
    }.items():
        _equal(state.get(field), expected, "source-state " + field)
    trace = state.get("command_trace")
    if not isinstance(trace, list) or not all(isinstance(command, str) for command in trace):
        raise RuntimeError(f"{planned['capture_id']}: source command trace is missing or malformed")
    starts = [command for command in trace if re.match(r"^TX\s+START\b", command, flags=re.IGNORECASE)]
    _check_tx_off(state.get("pre_info") or {}, planned["capture_id"] + " pre-capture TX INFO")
    _check_tx_off(state.get("post_info") or {}, planned["capture_id"] + " post-capture TX INFO")
    active = planned["role"] == "active"
    expected_frame = {0: "55d301a5f5", 1: "55d3023c0c", 2: "55d3039646"}[planned["profile"]]
    if active:
        for field, expected in {
            "tx_start_count": 1,
            "start_command_sent": True,
            "start_verified": True,
            "frame_complete_verified": True,
            "stop_verified": True,
            "frame_profile_id": planned["profile"],
            "frame_hex": expected_frame,
        }.items():
            actual = state.get(field)
            if field == "frame_hex" and isinstance(actual, str):
                actual = actual.lower()
            _equal(actual, expected, "active source-state " + field)
        if len(starts) != 1 or active_control is None:
            raise RuntimeError(f"{planned['capture_id']}: active row lacks exactly one recorded TX START")
    else:
        for field, expected in {
            "tx_start_count": 0,
            "start_command_sent": False,
            "start_verified": False,
            "frame_complete_verified": False,
            "stop_verified": True,
            "frame_profile_id": None,
            "frame_hex": None,
        }.items():
            _equal(state.get(field), expected, "off source-state " + field)
        if starts:
            raise RuntimeError(f"{planned['capture_id']}: source-off row contains a TX START command")


def verify_replay(
    synthesis_root: Path,
    lab_root: Path,
    plan_path: Path,
    manifest_path: Path,
    templates_path: Path,
    replay_path: Path,
) -> dict[str, Any]:
    schedule_oracle = _load_module(
        "sdr8266_prospective_schedule_oracle",
        lab_root / "tests/e4_prospective_holdout_oracle.py",
    )
    repeat_oracle = _load_module(
        "sdr8266_repeat_shape_oracle",
        lab_root / "tests/e4_repeat_shape_oracle.py",
    )
    schedule_oracle.verify_all(lab_root, synthesis_root, plan_path, templates_path)

    plan_bytes, plan = schedule_oracle.read_json(plan_path)
    _manifest_bytes, manifest = schedule_oracle.read_json(manifest_path)
    templates_bytes, templates_artifact = schedule_oracle.read_json(templates_path)
    _replay_bytes, replay = schedule_oracle.read_json(replay_path)
    plan_hash = schedule_oracle.canonical_text_sha256(plan_bytes)
    template_hash = schedule_oracle.canonical_text_sha256(templates_bytes)
    _equal(str(manifest.get("plan_sha256", "")).lower(), plan_hash.lower(), "manifest plan hash")
    _equal(str(replay.get("plan_sha256", "")).lower(), plan_hash.lower(), "replay plan hash")
    _equal(str(plan.get("reference_template_sha256", "")).lower(), template_hash.lower(), "plan template hash")
    _equal(str(replay.get("template_artifact_sha256", "")).lower(), template_hash.lower(), "replay template hash")
    if manifest.get("schema") != "sdr8266-e4-prospective-holdout-captures-v1":
        raise RuntimeError("manifest has an unsupported prospective E4 schema")
    if len(manifest.get("records", [])) != 36 or len(replay.get("records", [])) != 36:
        raise RuntimeError("prospective E4 replay must retain all 36 planned captures")
    if replay.get("hardware_accessed_by_replay") is not False or replay.get("radio_emission_by_replay") is not False:
        raise RuntimeError("offline replay claims hardware access or RF emission")
    preflight_ms, postrun_ms = _validate_session(schedule_oracle, synthesis_root, manifest, plan_hash)

    old_raw: set[str] = set()
    old_sidecars: set[str] = set()
    old_metadata: set[str] = set()
    old_paths: set[str] = set()
    for row in templates_artifact["old_capture_exclusion_ledger"]:
        old_raw.add(str(row["raw_sha256"]).lower())
        old_sidecars.add(str(row["sidecar_sha256"]).lower())
        old_metadata.add(str(row["metadata_sha256"]).lower())
        old_paths.update((row["raw_path"], row["sidecar_path"], row["metadata_path"]))

    result_records = replay["records"]
    results_by_id = {row.get("capture_id"): row for row in result_records}
    if len(results_by_id) != 36:
        raise RuntimeError("replay has duplicate or missing capture identifiers")
    matched_results = replay.get("matched_pairs")
    if not isinstance(matched_results, list) or len(matched_results) != 18:
        raise RuntimeError("replay must include all 18 matched pair summaries")
    matched_by_id = {row.get("pair_id"): row for row in matched_results}
    if len(matched_by_id) != 18:
        raise RuntimeError("replay has duplicate matched pair identifiers")

    used_hashes: dict[str, set[str]] = {key: set() for key in ("raw", "sidecar", "metadata", "source_state", "binding")}
    used_paths: set[str] = set()
    result_pairs: dict[str, list[dict[str, Any]]] = {}
    maximum_fit_error = 0.0
    maximum_score_error = 0.0
    active_exact = 0
    off_exact = 0
    binding_timeline: list[tuple[float, float, str]] = []

    for index, planned in enumerate(plan["schedule"]):
        manifest_row = manifest["records"][index]
        result = result_records[index]
        identity_fields = (
            "capture_id", "sequence", "block", "pair_index_in_block", "profile", "role", "pair_id", "active_first",
        )
        for key in identity_fields:
            _equal(manifest_row.get(key), planned[key], f"manifest {key} row {index}")
            _equal(result.get(key), planned[key], f"replay {key} row {index}")
        for key in ("raw", "sidecar", "metadata", "source_state", "binding"):
            if not isinstance(manifest_row.get(key), dict):
                raise RuntimeError(f"row {index} lacks a pinned {key} reference")
            ref = manifest_row[key]
            path_value = ref.get("path")
            digest = ref.get("sha256")
            if not isinstance(path_value, str) or not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest):
                raise RuntimeError(f"row {index} has malformed {key} path/hash identity")
            if path_value in used_paths:
                raise RuntimeError(f"duplicate prospective evidence path: {path_value}")
            used_paths.add(path_value)

        raw = schedule_oracle.read_pinned(
            synthesis_root, manifest_row["raw"]["path"], manifest_row["raw"]["sha256"]
        )
        sidecar_bytes = schedule_oracle.read_pinned(
            synthesis_root, manifest_row["sidecar"]["path"], manifest_row["sidecar"]["sha256"]
        )
        metadata_bytes = schedule_oracle.read_pinned(
            synthesis_root, manifest_row["metadata"]["path"], manifest_row["metadata"]["sha256"]
        )
        state_bytes = schedule_oracle.read_pinned(
            synthesis_root, manifest_row["source_state"]["path"], manifest_row["source_state"]["sha256"]
        )
        binding_bytes = schedule_oracle.read_pinned(
            synthesis_root, manifest_row["binding"]["path"], manifest_row["binding"]["sha256"]
        )
        raw_hash = schedule_oracle.sha256(raw).lower()
        sidecar_hash = schedule_oracle.sha256(sidecar_bytes).lower()
        metadata_hash = schedule_oracle.sha256(metadata_bytes).lower()
        state_hash = schedule_oracle.sha256(state_bytes).lower()
        binding_hash = schedule_oracle.sha256(binding_bytes).lower()
        hashes = {"raw": raw_hash, "sidecar": sidecar_hash, "metadata": metadata_hash,
                  "source_state": state_hash, "binding": binding_hash}
        for kind, digest in hashes.items():
            if digest in used_hashes[kind]:
                raise RuntimeError(f"duplicate {kind} SHA-256 in prospective holdout")
            used_hashes[kind].add(digest)
        if binding_hash == state_hash:
            raise RuntimeError("source-state and acquisition-binding receipts are not distinct artifacts")
        for digest in (raw_hash, sidecar_hash, metadata_hash):
            if digest in old_raw | old_sidecars | old_metadata:
                raise RuntimeError("prospective holdout overlaps a historical raw/metadata/sidecar identity")
        for evidence_path in (manifest_row["raw"]["path"], manifest_row["sidecar"]["path"], manifest_row["metadata"]["path"]):
            if evidence_path in old_paths:
                raise RuntimeError("prospective holdout reuses a historical capture path")

        expected_result_refs = {
            "raw_path": manifest_row["raw"]["path"], "raw_sha256": raw_hash,
            "sidecar_path": manifest_row["sidecar"]["path"], "sidecar_sha256": sidecar_hash,
            "metadata_path": manifest_row["metadata"]["path"], "metadata_sha256": metadata_hash,
            "source_state_path": manifest_row["source_state"]["path"], "source_state_sha256": state_hash,
            "binding_path": manifest_row["binding"]["path"], "binding_sha256": binding_hash,
        }
        for field, expected in expected_result_refs.items():
            actual = result.get(field)
            if field.endswith("sha256"):
                _equal(str(actual or "").lower(), expected.lower(), f"replay {field} row {index}")
            else:
                _equal(actual, expected, f"replay {field} row {index}")

        if len(raw) != 4096:
            raise RuntimeError(f"row {index} is not exactly 1024 little-endian u32 values")
        samples = [float(value[0]) for value in struct.iter_unpack("<I", raw)]
        capture = json.loads(sidecar_bytes.decode("utf-8"))
        metadata = json.loads(metadata_bytes.decode("utf-8"))
        state = json.loads(state_bytes.decode("utf-8"))
        binding = json.loads(binding_bytes.decode("utf-8"))
        e4 = capture.get("e4_series") or {}
        expected_rate = float(e4["sample_rate_hz_derived"])
        _check_close(result["sample_rate_hz_reported"], expected_rate, 1e-12, f"sample rate row {index}")
        metadata_name = e4.get("metadata_file")
        if not isinstance(metadata_name, str) or not metadata_name or "/" in metadata_name or "\\" in metadata_name:
            raise RuntimeError(f"E4 metadata filename is not a basename for row {index}")
        raw_parent = PurePosixPath(manifest_row["raw"]["path"].replace("\\", "/")).parent
        resolved_metadata_path = (raw_parent / metadata_name).as_posix()
        _equal(manifest_row["metadata"]["path"].replace("\\", "/"), resolved_metadata_path, f"metadata path binding row {index}")
        _equal(manifest_row["metadata"]["sha256"].lower(), str(e4.get("metadata_sha256", "")).lower(), f"metadata hash binding row {index}")
        expected_metadata = {
            "format": "SDR8266-E4U32-v1",
            "endianness": "little",
            "register": "0x600005E4",
            "raw_file": Path(manifest_row["raw"]["path"]).name,
            "raw_sha256": raw_hash,
            "sample_count": 1024,
            "iq_sample_stride": 4,
            "sample_decimation": 16,
            "estimator_window_k": 11,
        }
        for field, expected in expected_metadata.items():
            actual = metadata.get(field)
            if field == "raw_sha256":
                _equal(str(actual or "").lower(), expected, f"E4 metadata {field} row {index}")
            else:
                _equal(actual, expected, f"E4 metadata {field} row {index}")
        _check_close(metadata.get("e4_sample_rate_hz_derived"), expected_rate, 1e-9, f"metadata sample rate row {index}")
        for field, expected in {"count": 1024, "scale": "unsigned raw E4 register values; uncalibrated"}.items():
            _equal(result["raw_scalar"].get(field), expected, f"raw summary {field} row {index}")
        summary = _raw_summary(samples)
        for field in ("mean", "median", "rms"):
            maximum_fit_error = max(maximum_fit_error, _check_close(
                result["raw_scalar"].get(field), summary[field], 1e-6, f"raw summary {field} row {index}"
            ))

        if manifest_row["source_state"].get("device_alias") != "Board B":
            raise RuntimeError("source-state receipt device alias is not Board B")
        phase = "post_active" if planned["role"] == "active" else "off_capture"
        _equal(manifest_row["source_state"].get("phase"), phase, f"source-state manifest phase row {index}")
        _equal(capture.get("claim_class"), "PHYSICAL", f"receiver sidecar claim class row {index}")
        _equal(capture.get("device_alias"), "Board A", f"receiver sidecar device alias row {index}")
        firmware = capture.get("firmware") or {}
        preparation = capture.get("receiver_preparation") or {}
        for field, value in {
            "chip": "ESP8266EX", "firmware": "sdr8266-rx-iqest", "version": "0.1.10", "radio": "off",
            "rx_gain_capture_profile": "sp8esa-rf0-vga0", "rx_gain_capture_rf": 0,
            "rx_gain_capture_vga": 0, "rx_pll_offset_units": 0,
        }.items():
            _equal(firmware.get(field), value, f"receiver firmware {field} row {index}")
        for field, value in {
            "readback_verified": True, "gain_profile": "sp8esa-rf0-vga0", "rf_gain_code": 0, "vga_gain_code": 0,
        }.items():
            _equal(preparation.get(field), value, f"receiver preparation {field} row {index}")
        for field, value in {
            "receiver_prepared_before_capture": True, "receiver_prepare_pll_offset_units": 0,
            "transmitter_state_verified_off": True, "channel": 1, "requested_samples": 4096,
            "received_samples": 4096, "sample_decimation": 16, "window_k": 11,
        }.items():
            _equal(capture.get(field), value, f"receiver capture {field} row {index}")
        for field, value in {"sample_count": 1024, "sample_stride": 4}.items():
            _equal(e4.get(field), value, f"E4 sidecar {field} row {index}")
        _equal(str(e4.get("raw_sha256", "")).lower(), raw_hash, f"E4 sidecar raw hash row {index}")
        _equal(e4.get("raw_file"), Path(manifest_row["raw"]["path"]).name, f"E4 sidecar raw file row {index}")

        control = capture.get("transmission_control")
        if planned["role"] == "active":
            _check_active_control(capture, planned)
        elif control is not None or capture.get("transmitter_state_verified_off") is not True:
            raise RuntimeError(f"off row {index} contains active TX state or lacks verified source-off metadata")
        _validate_row_source_state(state, planned, control)

        binding_identity = {
            "schema": "sdr8266-e4-prospective-capture-binding-v1",
            "plan_sha256": plan_hash,
            "capture_id": planned["capture_id"], "sequence": planned["sequence"],
            "block": planned["block"], "profile": planned["profile"], "role": planned["role"],
            "pair_id": planned["pair_id"], "active_first": planned["active_first"],
            "receiver_alias": "Board A", "source_alias": "Board B",
        }
        for field, expected in binding_identity.items():
            actual = binding.get(field)
            if field == "plan_sha256":
                _equal(str(actual or "").lower(), expected.lower(), f"binding {field} row {index}")
            else:
                _equal(actual, expected, f"binding {field} row {index}")
        for ref_name, manifest_name in (("raw", "raw"), ("sidecar", "sidecar"), ("metadata", "metadata"), ("source_state", "source_state")):
            actual_ref = binding.get(ref_name) or {}
            expected_ref = manifest_row[manifest_name]
            _equal(actual_ref.get("path"), expected_ref["path"], f"binding {ref_name} path row {index}")
            _equal(str(actual_ref.get("sha256", "")).lower(), expected_ref["sha256"].lower(), f"binding {ref_name} hash row {index}")
        started_ms = _utc_ms(binding.get("started_utc"), f"binding start row {index}")
        completed_ms = _utc_ms(binding.get("completed_utc"), f"binding complete row {index}")
        if completed_ms < started_ms or started_ms < preflight_ms or completed_ms > postrun_ms:
            raise RuntimeError(f"capture binding timestamps fall outside the session for row {index}")
        binding_timeline.append((started_ms, completed_ms, planned["capture_id"]))

        fit = None
        tail = None
        try:
            fit, tail = repeat_oracle._fit_header_and_tail(samples, expected_rate)
        except repeat_oracle.VerificationError as error:
            raise RuntimeError(f"holdout row {index} has no independently valid receiver fit: {error}") from error
        _equal(result.get("fit_complete"), True, f"fit completeness row {index}")
        _equal(result.get("header_fit", {}).get("start_sample"), fit["start_sample"], f"fit start row {index}")
        _equal(result.get("header_fit", {}).get("header_errors"), fit["header_errors"], f"fit errors row {index}")
        _equal(result.get("header_fit", {}).get("accepted"), fit["accepted"], f"fit accepted row {index}")
        for result_key, oracle_key in (
            ("period_samples", "period_samples"), ("clock_factor", "clock_factor"), ("score", "score"),
            ("threshold", "threshold"), ("mark_minus_space", "mark_minus_space"),
        ):
            maximum_fit_error = max(maximum_fit_error, _check_close(
                result["header_fit"][result_key], fit[oracle_key], 1e-7, f"fit {result_key} row {index}"
            ))
        levels = _fitted_levels(samples, fit)
        frame_hex, crc_valid = _decode_frame(levels, fit["threshold"], fit["mark_minus_space"])
        _equal(result.get("decoded_frame_hex"), frame_hex, f"decoded frame row {index}")
        _equal(result.get("decoded_crc_valid"), crc_valid, f"decoded CRC row {index}")
        expected_frame = planned["expected_frame_hex"] or {0: "55d301a5f5", 1: "55d3023c0c", 2: "55d3039646"}[planned["profile"]]
        exact_frame = frame_hex == expected_frame and crc_valid
        _equal(result.get("exact_expected_frame_and_crc"), exact_frame, f"exact frame row {index}")
        active_exact += int(planned["role"] == "active" and exact_frame)
        off_exact += int(planned["role"] == "off" and exact_frame)

        expected_correlations = {
            str(profile): _pearson(tail, templates_artifact["templates"][str(profile)])
            for profile in (0, 1, 2)
        }
        actual_correlations = result.get("shape_correlations_by_profile_template")
        if not isinstance(actual_correlations, dict) or set(actual_correlations) != {"0", "1", "2"}:
            raise RuntimeError(f"row {index} does not report all three frozen-template correlations")
        for profile, expected in expected_correlations.items():
            maximum_score_error = max(maximum_score_error, _check_close(
                actual_correlations.get(profile), expected, 1e-9, f"profile {profile} template score row {index}"
            ))
        own = expected_correlations[str(planned["profile"])]
        _check_close(result.get("shape_correlation_to_profile_template"), own, 1e-9, f"own template score row {index}")
        wrong = {profile: score for profile, score in expected_correlations.items() if int(profile) != planned["profile"]}
        reported_wrong = result.get("shape_correlation_to_wrong_profile_templates") or {}
        if set(reported_wrong) != set(wrong):
            raise RuntimeError(f"row {index} wrong-profile correlation map is incomplete")
        for profile, expected in wrong.items():
            maximum_score_error = max(maximum_score_error, _check_close(
                reported_wrong.get(profile), expected, 1e-9, f"wrong profile {profile} score row {index}"
            ))

        result_pairs.setdefault(planned["pair_id"], []).append({
            "capture_id": planned["capture_id"], "sequence": planned["sequence"],
            "block": planned["block"], "pair_index_in_block": planned["pair_index_in_block"],
            "profile": planned["profile"], "role": planned["role"], "active_first": planned["active_first"],
            "score": own, "correlations": expected_correlations,
            "expected_frame": expected_frame, "frame_hex": frame_hex, "crc_valid": crc_valid,
        })

    binding_timeline.sort()
    for index, (started, completed, capture_id) in enumerate(binding_timeline):
        if index and started <= binding_timeline[index - 1][1]:
            raise RuntimeError(f"capture binding timestamps are not strictly sequential at {capture_id}")

    pairs = []
    for pair_id, members in result_pairs.items():
        members.sort(key=lambda row: row["sequence"])
        if len(members) != 2:
            raise RuntimeError(f"pair {pair_id} is incomplete")
        active = next(row for row in members if row["role"] == "active")
        off = next(row for row in members if row["role"] == "off")
        first, second = members
        if active["profile"] != off["profile"] or active["block"] != off["block"] \
                or active["pair_index_in_block"] != off["pair_index_in_block"] \
                or active["active_first"] != off["active_first"]:
            raise RuntimeError(f"pair {pair_id} has inconsistent planned identities")
        expected_pair = {
            "pair_id": pair_id, "block": active["block"], "pair_index_in_block": active["pair_index_in_block"],
            "profile": active["profile"], "active_first": active["active_first"],
            "active_correlation": active["score"], "off_correlation": off["score"],
            "active_minus_off": active["score"] - off["score"],
            "active_minus_wrong_profile_max": active["score"] - max(
                active["correlations"][str(p)] for p in (0, 1, 2) if p != active["profile"]
            ),
            "active_correlations_by_profile": active["correlations"],
            "off_correlations_by_profile": off["correlations"],
            "first_score": first["score"], "second_score": second["score"],
            "active_score": active["score"], "off_score": off["score"],
            "active_exact_frame_and_crc": active["frame_hex"] == active["expected_frame"] and active["crc_valid"],
            "off_exact_expected_frame_and_crc": off["frame_hex"] == off["expected_frame"] and off["crc_valid"],
        }
        actual_pair = matched_by_id.get(pair_id)
        if actual_pair is None:
            raise RuntimeError(f"replay omits matched pair {pair_id}")
        for field, expected in expected_pair.items():
            actual = actual_pair.get(field)
            if isinstance(expected, dict):
                if not isinstance(actual, dict) or set(actual) != set(expected):
                    raise RuntimeError(f"pair {pair_id} {field} map differs")
                for subfield, score in expected.items():
                    maximum_score_error = max(maximum_score_error, _check_close(
                        actual.get(subfield), score, 1e-9, f"pair {pair_id} {field} profile {subfield}"
                    ))
            elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
                maximum_score_error = max(maximum_score_error, _check_close(
                    actual, expected, 1e-9, f"pair {pair_id} {field}"
                ))
            else:
                _equal(actual, expected, f"pair {pair_id} {field}")
        pairs.append({
            "block": active["block"], "pair_index_in_block": active["pair_index_in_block"],
            "profile": active["profile"], "active_first": active["active_first"],
            "first_score": first["score"], "second_score": second["score"],
            "active_score": active["score"], "off_score": off["score"],
            "active_correlations_by_profile": active["correlations"],
            "off_correlations_by_profile": off["correlations"],
        })
    if len(pairs) != 18:
        raise RuntimeError("expected all 18 complete shape pairs")

    primary = _exact_profile_order_randomization(pairs, plan)
    secondary = _exact_source_state_randomization(pairs)
    shape_gate = replay.get("shape_gate") or {}
    primary_report = shape_gate.get("profile_specificity_randomization") or {}
    secondary_report = shape_gate.get("secondary_source_state_association") or {}
    _equal(primary_report.get("status"), "COMPUTED", "primary profile randomization computation status")
    _equal(primary_report.get("role"), "PRIMARY_PROFILE_SPECIFIC_SHAPE_TEST", "primary randomization role")
    _equal(primary_report.get("assignments"), 720, "primary profile randomization assignment count")
    _check_close(primary_report.get("statistic_mean_active_profile_margin"),
                 primary["statistic_mean_active_profile_margin"], 1e-9, "primary active specificity statistic")
    _check_close(primary_report.get("statistic_mean_off_profile_margin"),
                 primary["statistic_mean_off_profile_margin"], 1e-9, "primary off specificity statistic")
    _check_close(primary_report.get("statistic_mean_active_minus_off_profile_margin"),
                 primary["statistic_mean_active_minus_off_profile_margin"], 1e-9, "primary profile statistic")
    _check_close(primary_report.get("p_value_active_profile_margin_one_sided"),
                 primary["p_value_active_profile_margin_one_sided"], 1e-15, "active-only profile p value")
    _check_close(primary_report.get("p_value_one_sided"), primary["p_value_one_sided"], 1e-15, "primary profile p value")
    _equal(secondary_report.get("status"), "COMPUTED", "secondary source-state randomization computation status")
    _equal(secondary_report.get("role"), "SECONDARY_SOURCE_STATE_ASSOCIATION", "secondary randomization role")
    _equal(secondary_report.get("assignments"), 8000, "secondary source-state randomization assignment count")
    _check_close(secondary_report.get("statistic_mean_active_minus_off"),
                 secondary["statistic_mean_active_minus_off"], 1e-9, "secondary source-state statistic")
    _check_close(secondary_report.get("p_value_one_sided"), secondary["p_value_one_sided"], 1e-15, "secondary source-state p value")
    _equal(shape_gate.get("valid_matched_pairs"), 18, "valid shape pair count")
    expected_gate = "PASS" if (
        primary["p_value_one_sided"] <= 0.05
        and primary["p_value_active_profile_margin_one_sided"] <= 0.05
        and primary["statistic_mean_active_profile_margin"] > 0
        and primary["statistic_mean_active_minus_off_profile_margin"] > 0
    ) else "FAIL"
    _equal(shape_gate.get("status"), expected_gate, "primary shape gate")

    for profile in (0, 1, 2):
        profile_pairs = [pair for pair in pairs if pair["profile"] == profile]
        summary = next((row for row in shape_gate.get("by_profile", []) if row.get("profile") == profile), None)
        if summary is None:
            raise RuntimeError(f"replay omits profile {profile} summary")
        _equal(summary.get("pairs"), 6, f"profile {profile} matched-pair count")
        active_exact_profile = sum(row["role"] == "active" and row.get("exact_expected_frame_and_crc") is True
                                   for row in result_records if row["profile"] == profile)
        off_exact_profile = sum(row["role"] == "off" and row.get("exact_expected_frame_and_crc") is True
                                for row in result_records if row["profile"] == profile)
        _equal(summary.get("active_exact_frame_and_crc"), active_exact_profile, f"profile {profile} active exact-frame count")
        _equal(summary.get("off_exact_expected_frame_and_crc"), off_exact_profile, f"profile {profile} off exact-frame count")
        expected_delta_median = _median([row["active_score"] - row["off_score"] for row in profile_pairs])
        _check_close(summary.get("active_minus_off_median"), expected_delta_median, 1e-9, f"profile {profile} median margin")

    _equal(replay.get("integrity_gate"), "PASS", "integrity gate")
    _equal(replay.get("source_state_gate"), "PASS", "source-state gate")
    _equal(replay["exact_frame_recovery"].get("active_exact_frame_and_crc"), active_exact, "active exact-frame count")
    _equal(replay["exact_frame_recovery"].get("off_exact_expected_frame_and_crc"), off_exact, "off exact-frame count")
    return {
        "status": "PASS",
        "records": 36,
        "pairs": 18,
        "active_exact_frame_and_crc": active_exact,
        "off_exact_expected_frame_and_crc": off_exact,
        "profile_randomization_assignments": primary["assignments"],
        "profile_randomization_statistic": primary["statistic_mean_active_minus_off_profile_margin"],
        "profile_active_specificity_statistic": primary["statistic_mean_active_profile_margin"],
        "profile_active_specificity_p_value": primary["p_value_active_profile_margin_one_sided"],
        "profile_randomization_p_value": primary["p_value_one_sided"],
        "source_state_randomization_assignments": secondary["assignments"],
        "source_state_randomization_statistic": secondary["statistic_mean_active_minus_off"],
        "source_state_randomization_p_value": secondary["p_value_one_sided"],
        "maximum_fit_or_scalar_error": maximum_fit_error,
        "maximum_shape_error": maximum_score_error,
        "claim_scope": "prospective one-session owned-source comparison only",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthesis_root", type=Path)
    parser.add_argument("lab_root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("templates", type=Path)
    parser.add_argument("replay", type=Path)
    args = parser.parse_args()
    result = verify_replay(
        args.synthesis_root,
        args.lab_root,
        args.plan,
        args.manifest,
        args.templates,
        args.replay,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
