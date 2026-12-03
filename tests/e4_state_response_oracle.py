#!/usr/bin/env python3
"""Independent standard-library oracle for the frozen E4 one-pole replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any


EXPECTED_REVISION = "c3bc9bcd3965abac5e473c1eeee44645ece54b03"
EXPECTED_GAIN_PROFILE = "sp8esa-rf0-vga0"
GROUPS = ("evening_failure_0", "evening_failure_1", "evening_failure_2")
HEADER = (0x55, 0xD3)
HEADER_BITS = tuple((byte >> shift) & 1 for byte in HEADER for shift in range(7, -1, -1))
FRAME_SYMBOLS = 40
APERTURE = 0.6
CLOCK_STEPS = 61
CLOCK_RANGE = 0.03
SYMBOL_SECONDS = 0.03
TAUS = tuple(index / 20 for index in range(11))
FIT_TOLERANCE = 1e-7
SCORE_TOLERANCE = 1e-7


class VerificationError(RuntimeError):
    """Raised when a pinned source or independent replay differs from receipt."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_text_sha256(data: bytes) -> str:
    return _sha256(data.decode("utf-8").replace("\r\n", "\n").encode("utf-8"))


def _safe_read(root: Path, relative: str, expected_hash: str) -> bytes:
    normalized = relative.replace("\\", "/")
    parts = normalized.split("/")
    if not normalized or normalized.startswith("/") or any(part in ("", "..") for part in parts):
        raise VerificationError(f"unsafe source path: {relative}")
    root_path = root.resolve()
    candidate = root_path.joinpath(*parts).resolve()
    try:
        candidate.relative_to(root_path)
    except ValueError as error:
        raise VerificationError(f"source path escapes data root: {relative}") from error
    data = candidate.read_bytes()
    actual = _sha256(data)
    if actual.lower() != expected_hash.lower():
        raise VerificationError(f"SHA-256 mismatch for {relative}: {actual}")
    return data


def _mean(values: list[float]) -> float:
    if not values:
        raise VerificationError("empty numeric vector")
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def _pearson(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        raise VerificationError("correlation shape mismatch")
    left_mean = _mean(left)
    right_mean = _mean(right)
    cross = 0.0
    left_energy = 0.0
    right_energy = 0.0
    for x, y in zip(left, right):
        a = x - left_mean
        b = y - right_mean
        cross += a * b
        left_energy += a * a
        right_energy += b * b
    denominator = math.sqrt(left_energy * right_energy)
    return max(-1.0, min(1.0, cross / denominator)) if denominator else 0.0


def _bits(data: list[int] | tuple[int, ...]) -> list[int]:
    return [(byte >> shift) & 1 for byte in data for shift in range(7, -1, -1)]


def _crc8(data: list[int]) -> int:
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (((value << 1) ^ 7) if value & 0x80 else value << 1) & 0xFF
    return value


def _decode_u32(data: bytes, count: int, relative: str) -> list[float]:
    if len(data) != count * 4 or count < 1:
        raise VerificationError(f"E4 byte/count mismatch: {relative}")
    return [float(row[0]) for row in struct.iter_unpack("<I", data)]


def _response_coefficients(tau: float) -> tuple[float, float]:
    if tau == 0:
        return 0.0, 0.0
    aperture = (tau / APERTURE) * (math.exp(-0.2 / tau) - math.exp(-0.8 / tau))
    return aperture, math.exp(-1.0 / tau)


def _expected_header_response(tau: float) -> list[float]:
    aperture, end = _response_coefficients(tau)
    state = float(HEADER_BITS[0])
    predicted: list[float] = []
    for bit in HEADER_BITS:
        bit_value = float(bit)
        predicted.append(bit_value + aperture * (state - bit_value))
        state = bit_value + end * (state - bit_value)
    return predicted


def _integral(prefix: list[float], samples: list[float], position: float) -> float:
    index = math.floor(position)
    return prefix[index] + (position - index) * samples[index] if index < len(samples) else prefix[index]


def _aperture_value(prefix: list[float], samples: list[float], start: int,
                    period: float, symbol: int) -> float:
    low = start + (symbol + (1.0 - APERTURE) / 2.0) * period
    high = low + APERTURE * period
    return (_integral(prefix, samples, high) - _integral(prefix, samples, low)) / (high - low)


def _fit_positive(measured: list[float], predicted: list[float]) -> dict[str, float] | None:
    predicted_mean = _mean(predicted)
    measured_mean = _mean(measured)
    covariance = 0.0
    predicted_energy = 0.0
    for measured_value, predicted_value in zip(measured, predicted):
        model_delta = predicted_value - predicted_mean
        covariance += model_delta * (measured_value - measured_mean)
        predicted_energy += model_delta * model_delta
    if not predicted_energy:
        return None
    gain = covariance / predicted_energy
    correlation = _pearson(measured, predicted)
    if gain <= 0 or not math.isfinite(gain) or correlation <= 0:
        return None
    offset = measured_mean - gain * predicted_mean
    if not math.isfinite(offset):
        return None
    return {"offset": offset, "gain": gain, "correlation": correlation}


def _tie_key(candidate: dict[str, float | int]) -> tuple[float, float, float, int]:
    return (
        float(candidate["tau"]), abs(float(candidate["factor"]) - 1.0),
        float(candidate["factor"]), int(candidate["start"]),
    )


def _state_response_receiver(samples: list[float], sample_rate_hz: float) -> dict[str, Any]:
    if len(samples) < 64 or not math.isfinite(sample_rate_hz) or sample_rate_hz <= 0:
        raise VerificationError("invalid receiver samples/rate")
    prefix = [0.0]
    for sample in samples:
        prefix.append(prefix[-1] + sample)
    nominal = sample_rate_hz * SYMBOL_SECONDS
    predicted_headers = {tau: _expected_header_response(tau) for tau in TAUS}
    selected: dict[str, float | int] | None = None
    candidate_count = 0
    for period_index in range(CLOCK_STEPS):
        factor = 1.0 - CLOCK_RANGE + 2.0 * CLOCK_RANGE * period_index / (CLOCK_STEPS - 1)
        period = nominal * factor
        last_start = math.floor(len(samples) - FRAME_SYMBOLS * period)
        for start in range(last_start + 1):
            measured = [_aperture_value(prefix, samples, start, period, symbol)
                        for symbol in range(len(HEADER_BITS))]
            for tau in TAUS:
                candidate_count += 1
                fit = _fit_positive(measured, predicted_headers[tau])
                if fit is None:
                    continue
                trial: dict[str, float | int] = {
                    "start": start, "period": period, "factor": factor,
                    "tau": tau, **fit,
                }
                if (selected is None
                        or float(trial["correlation"]) > float(selected["correlation"]) + 1e-12
                        or (abs(float(trial["correlation"]) - float(selected["correlation"])) <= 1e-12
                            and _tie_key(trial) < _tie_key(selected))):
                    selected = trial

    if selected is None:
        return {
            "algorithm": "e4-one-pole-scalar-header-only-v1",
            "result": "NO_POSITIVE_HEADER_FIT",
            "candidates": candidate_count,
            "sample_count": len(samples),
            "sample_rate_hz_reported": sample_rate_hz,
        }

    start = int(selected["start"])
    period = float(selected["period"])
    tau = float(selected["tau"])
    offset = float(selected["offset"])
    gain = float(selected["gain"])
    correlation = float(selected["correlation"])
    aperture_coefficient, end_coefficient = _response_coefficients(tau)
    means = [_aperture_value(prefix, samples, start, period, symbol)
             for symbol in range(FRAME_SYMBOLS)]
    state = float(HEADER_BITS[0])
    decisions: list[int] = []
    for value in means:
        normalized = (value - offset) / gain
        estimate = (normalized - aperture_coefficient * state) / (1.0 - aperture_coefficient)
        bit = int(estimate > 0.5)
        decisions.append(bit)
        state = bit + end_coefficient * (state - bit)
    header_errors = sum(bit != expected for bit, expected in zip(decisions[:16], HEADER_BITS))
    header_accepted = correlation >= 0.65 and header_errors <= 1
    decoded_bytes = [sum(bit << (7 - index) for index, bit in enumerate(decisions[start:start + 8]))
                     for start in range(0, 40, 8)]
    decoded_hex = "".join(f"{byte:02x}" for byte in decoded_bytes)
    tail_hex = "".join(f"{byte:02x}" for byte in decoded_bytes[2:])
    crc_valid = header_accepted and _crc8([HEADER[1], decoded_bytes[2], decoded_bytes[3]]) == decoded_bytes[4]
    return {
        "algorithm": "e4-one-pole-scalar-header-only-v1",
        "result": "HEADER_REJECT" if not header_accepted else "CRC_VALID" if crc_valid else "CRC_FAIL",
        "sample_count": len(samples),
        "sample_rate_hz_reported": sample_rate_hz,
        "candidates": candidate_count,
        "frame_start_sample": start,
        "period_samples": period,
        "period_factor_from_reported_nominal": float(selected["factor"]),
        "response_time_symbols": tau,
        "response_aperture_coefficient": aperture_coefficient,
        "response_end_state_coefficient": end_coefficient,
        "training_correlation": correlation,
        "fitted_offset": offset,
        "fitted_gain": gain,
        "header_errors": header_errors,
        "header_accepted": header_accepted,
        "decoded_hex": decoded_hex,
        "tail_hex": tail_hex,
        "crc_valid_after_single_lock": crc_valid,
        "decoded_bytes": decoded_bytes,
    }


def _fixed_receiver(samples: list[float], sample_rate_hz: float) -> dict[str, Any]:
    prefix = [0.0]
    for sample in samples:
        prefix.append(prefix[-1] + sample)
    nominal = sample_rate_hz * SYMBOL_SECONDS
    selected: dict[str, Any] | None = None
    candidates = 0
    for period_index in range(CLOCK_STEPS):
        factor = 1.0 - CLOCK_RANGE + 2.0 * CLOCK_RANGE * period_index / (CLOCK_STEPS - 1)
        period = nominal * factor
        last_start = math.floor(len(samples) - FRAME_SYMBOLS * period)
        for start in range(last_start + 1):
            levels = [_aperture_value(prefix, samples, start, period, symbol)
                      for symbol in range(len(HEADER_BITS))]
            score = _pearson(levels, list(HEADER_BITS))
            candidates += 1
            if (selected is None or score > selected["score"] + 1e-12
                    or (abs(score - selected["score"]) <= 1e-12
                        and abs(factor - 1.0) < abs(selected["factor"] - 1.0))):
                selected = {"start": start, "period": period, "factor": factor,
                            "score": score, "header_levels": levels}
    if selected is None:
        return {"algorithm": "preamble-only-1", "result": "NO_FULL_FRAME_WINDOW", "candidates": candidates}
    high = _mean([level for level, bit in zip(selected["header_levels"], HEADER_BITS) if bit])
    low = _mean([level for level, bit in zip(selected["header_levels"], HEADER_BITS) if not bit])
    threshold = (high + low) / 2.0
    levels = [_aperture_value(prefix, samples, int(selected["start"]), float(selected["period"]), symbol)
              for symbol in range(FRAME_SYMBOLS)]
    decisions = [int(level > threshold) for level in levels]
    header_errors = sum(bit != expected for bit, expected in zip(decisions[:16], HEADER_BITS))
    decoded_bytes = [sum(bit << (7 - index) for index, bit in enumerate(decisions[start:start + 8]))
                     for start in range(0, 40, 8)]
    decoded_hex = "".join(f"{byte:02x}" for byte in decoded_bytes)
    tail_hex = "".join(f"{byte:02x}" for byte in decoded_bytes[2:])
    header_accepted = selected["score"] >= 0.65 and header_errors <= 1 and high > low
    crc_valid = header_accepted and _crc8([HEADER[1], decoded_bytes[2], decoded_bytes[3]]) == decoded_bytes[4]
    return {
        "algorithm": "preamble-only-1",
        "result": "CRC_VALID" if header_accepted and crc_valid else "CRC_FAIL" if header_accepted else "HEADER_REJECT",
        "sample_count": len(samples),
        "sample_rate_hz": sample_rate_hz,
        "candidates": candidates,
        "frame_start_sample": selected["start"],
        "period_samples": selected["period"],
        "clock_factor": selected["factor"],
        "preamble_sync_correlation": selected["score"],
        "header_errors": header_errors,
        "header_accepted": header_accepted,
        "threshold": threshold,
        "mark_minus_space": high - low,
        "decoded_hex": decoded_hex,
        "tail_hex": tail_hex,
        "crc_valid_after_single_lock": crc_valid,
        "levels": levels,
    }


def _score(receiver: dict[str, Any], expected: str) -> dict[str, Any]:
    return {
        **receiver,
        "expected_tail_match": bool(receiver.get("header_accepted"))
        and receiver.get("tail_hex", "").lower() == expected[4:].lower(),
        "exact_frame_match": bool(receiver.get("header_accepted"))
        and receiver.get("crc_valid_after_single_lock") is True
        and receiver.get("decoded_hex", "").lower() == expected.lower(),
    }


def _stable_compare(actual: Any, expected: Any, location: str = "$") -> None:
    if isinstance(actual, bool) or isinstance(expected, bool):
        if actual is not expected:
            raise VerificationError(f"boolean mismatch at {location}: {actual!r} != {expected!r}")
        return
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        if abs(float(actual) - float(expected)) > FIT_TOLERANCE * max(1.0, abs(float(actual)), abs(float(expected))):
            raise VerificationError(f"numeric mismatch at {location}: {actual!r} != {expected!r}")
        return
    if actual is None or expected is None or not isinstance(actual, (dict, list)) or not isinstance(expected, (dict, list)):
        if actual != expected:
            raise VerificationError(f"value mismatch at {location}: {actual!r} != {expected!r}")
        return
    if isinstance(actual, list) and isinstance(expected, list):
        if len(actual) != len(expected):
            raise VerificationError(f"list length mismatch at {location}")
        for index, (left, right) in enumerate(zip(actual, expected)):
            _stable_compare(left, right, f"{location}[{index}]")
        return
    if set(actual) != set(expected):
        raise VerificationError(f"object shape mismatch at {location}")
    for key in actual:
        _stable_compare(actual[key], expected[key], f"{location}.{key}")


def _verify_source_files(lab_root: Path, receipt: dict[str, Any]) -> None:
    for source in receipt["source_files"]:
        path = source["path"]
        normalized = path.replace("\\", "/")
        if normalized.startswith("/") or ".." in normalized.split("/"):
            raise VerificationError(f"unsafe source path in receipt: {path}")
        candidate = lab_root.joinpath(*normalized.split("/")).resolve()
        try:
            candidate.relative_to(lab_root.resolve())
        except ValueError as error:
            raise VerificationError(f"receipt source escapes laboratory: {path}") from error
        actual = _canonical_text_sha256(candidate.read_bytes())
        if actual != source["sha256"]:
            raise VerificationError(f"source hash mismatch: {path}")


def _read_inputs(lab_root: Path, data_root: Path) -> tuple[list[dict[str, Any]], str, str]:
    archive_bytes = (lab_root / "research/receiver-inference-002/archive.json").read_bytes()
    archive = json.loads(archive_bytes.decode("utf-8"))
    manifest_path = lab_root / "evidence/derived/sdr-renaissance-001/dsp-inputs.json"
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if manifest.get("source_commit") != EXPECTED_REVISION:
        raise VerificationError("unexpected decoder input revision")
    archive_rows = [row for row in archive["records"]
                    if row.get("format") == "e4u32" and row.get("group") in GROUPS]
    inputs = [row for row in manifest["receivers"] if row.get("label") in GROUPS]
    if len(archive_rows) != 18 or len(inputs) != 18:
        raise VerificationError("expected exactly eighteen pinned evening E4 records")
    archive_by_path = {row["path"]: row for row in archive_rows}
    if len(archive_by_path) != len(archive_rows) or len({row["path"] for row in inputs}) != 18:
        raise VerificationError("duplicate archived or manifest E4 input")
    rows: list[dict[str, Any]] = []
    for input_row in inputs:
        archived = archive_by_path.get(input_row["path"])
        if archived is None:
            raise VerificationError(f"manifest input is absent from archive: {input_row['path']}")
        archive_role = "off" if input_row["role"] == "baseline" else input_row["role"]
        if (archived.get("revision") != EXPECTED_REVISION
                or archived.get("root") != "synthesis"
                or archived.get("group") != input_row["label"]
                or archived.get("role") != archive_role
                or archived.get("count") != input_row["sample_count"]
                or abs(float(archived.get("reportedSampleRate")) - float(input_row["sample_rate"])) > 1e-9):
            raise VerificationError(f"archive/input metadata mismatch: {input_row['path']}")
        expected = input_row.get("expected", "")
        if not re.fullmatch(r"[0-9a-fA-F]{10}", expected):
            raise VerificationError(f"invalid expected frame: {input_row['path']}")
        samples = _decode_u32(
            _safe_read(data_root, archived["path"], archived["sha256"]),
            int(archived["count"]), archived["path"],
        )
        sidecar_bytes = _safe_read(data_root, input_row["capture"], input_row["capture_receipt_sha256"])
        capture = json.loads(sidecar_bytes.decode("utf-8"))
        e4 = capture.get("e4_series")
        preparation = capture.get("receiver_preparation") or {}
        if (not isinstance(e4, dict)
                or str(e4.get("raw_sha256", "")).lower() != archived["sha256"].lower()
                or e4.get("sample_count") != archived["count"]
                or abs(float(e4.get("sample_rate_hz_derived")) - float(input_row["sample_rate"])) > 1e-9
                or capture.get("receiver_prepared_before_capture") is not True
                or capture.get("receiver_gain_profile_requested") != EXPECTED_GAIN_PROFILE
                or preparation.get("gain_profile") != EXPECTED_GAIN_PROFILE
                or preparation.get("readback_verified") is not True
                or preparation.get("rf_gain_code") != 0
                or preparation.get("vga_gain_code") != 0):
            raise VerificationError(f"capture sidecar identity/configuration mismatch: {input_row['path']}")
        configured_frame = (capture.get("transmission_control") or {}).get("configuration", {}).get("frame_hex")
        if input_row["role"] == "active" and configured_frame and configured_frame.lower() != expected.lower():
            raise VerificationError(f"active source sidecar frame mismatch: {input_row['path']}")
        rows.append({
            "group": input_row["label"],
            "role": archive_role,
            "pair": archived["pair"],
            "path": archived["path"],
            "sha256": archived["sha256"],
            "sample_count": archived["count"],
            "sample_rate": input_row["sample_rate"],
            "expected": expected.lower(),
            "capture_sidecar": input_row["capture"],
            "capture_sidecar_sha256": input_row["capture_receipt_sha256"],
            "samples": samples,
        })
    rows.sort(key=lambda row: (row["group"], row["pair"], 0 if row["role"] == "active" else 1))
    return rows, _canonical_text_sha256(archive_bytes), _canonical_text_sha256(manifest_bytes)


def _evaluate_record(row: dict[str, Any]) -> dict[str, Any]:
    fixed = _score(_fixed_receiver(row["samples"], float(row["sample_rate"])), row["expected"])
    state_response = _score(_state_response_receiver(row["samples"], float(row["sample_rate"])), row["expected"])
    return {
        "group": row["group"],
        "pair": row["pair"],
        "role": row["role"],
        "revision": EXPECTED_REVISION,
        "path": row["path"],
        "sha256": row["sha256"],
        "sample_count": row["sample_count"],
        "reported_cadence_hz": row["sample_rate"],
        "expected_frame_used_for_post_lock_scoring_only": row["expected"],
        "capture_sidecar": row["capture_sidecar"],
        "capture_sidecar_sha256": row["capture_sidecar_sha256"],
        "fixed_clock_header_only": fixed,
        "state_response_header_only": state_response,
    }


def _verify_receipt(lab_root: Path, data_root: Path, receipt_path: Path) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if (receipt.get("schema") != "sdr8266-e4-one-pole-state-response-replay-v1"
            or receipt.get("claim_class") != "RETROSPECTIVE_DESCRIPTIVE_MODEL_SENSITIVITY"
            or receipt.get("physical_operations") != "NOT_RUN"
            or receipt.get("hardware_accessed") is not False
            or receipt.get("radio_emission") is not False):
        raise VerificationError("receipt identity/scope mismatch")
    _verify_source_files(lab_root, receipt)
    rows, archive_hash, manifest_hash = _read_inputs(lab_root, data_root)
    if (receipt["inputs"].get("synthesis_revision") != EXPECTED_REVISION
            or receipt["inputs"].get("archive_manifest", {}).get("sha256") != archive_hash
            or receipt["inputs"].get("decoder_input_manifest", {}).get("sha256") != manifest_hash
            or receipt["inputs"].get("records") != 18
            or receipt["inputs"].get("matched_pairs") != 9):
        raise VerificationError("source manifest identity/count differs from receipt")
    actual_records = [_evaluate_record(row) for row in rows]
    if len(receipt.get("records", [])) != 18:
        raise VerificationError("receipt does not contain all eighteen records")
    for index, (actual, expected) in enumerate(zip(actual_records, receipt["records"])):
        _stable_compare(actual, expected, f"$.records[{index}]")

    by_pair: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in actual_records:
        by_pair.setdefault((record["group"], record["pair"]), []).append(record)
    if len(by_pair) != 9:
        raise VerificationError("expected exactly nine matched active/off pairs")
    pairs: list[dict[str, Any]] = []
    for (group, pair_id), members in sorted(by_pair.items()):
        active = next((row for row in members if row["role"] == "active"), None)
        off = next((row for row in members if row["role"] == "off"), None)
        if (len(members) != 2 or active is None or off is None
                or active["expected_frame_used_for_post_lock_scoring_only"]
                != off["expected_frame_used_for_post_lock_scoring_only"]):
            raise VerificationError(f"invalid matched pair: {group} {pair_id}")
        af = active["fixed_clock_header_only"]
        ac = active["state_response_header_only"]
        of = off["fixed_clock_header_only"]
        oc = off["state_response_header_only"]
        pairs.append({
            "group": group,
            "pair": pair_id,
            "baseline_active_exact_frame_recovered": af["exact_frame_match"],
            "state_response_active_exact_frame_recovered": ac["exact_frame_match"],
            "state_response_new_active_exact_frame_rescue": ac["exact_frame_match"] and not af["exact_frame_match"],
            "baseline_off_crc_valid_false_accept": of["crc_valid_after_single_lock"],
            "state_response_off_crc_valid_false_accept": oc["crc_valid_after_single_lock"],
            "state_response_off_expected_tail_match": oc["expected_tail_match"],
        })
    _stable_compare(pairs, receipt["pairs"], "$.pairs")

    groups: list[dict[str, Any]] = []
    for group in GROUPS:
        group_records = [row for row in actual_records if row["group"] == group]
        group_pairs = [row for row in pairs if row["group"] == group]

        def summarize(model: str, role: str) -> dict[str, int]:
            selected = [row for row in group_records if row["role"] == role]
            decisions = [row[model] for row in selected]
            return {
                "records": len(selected),
                "header_accepted": sum(bool(item["header_accepted"]) for item in decisions),
                "crc_valid_after_single_lock": sum(bool(item["crc_valid_after_single_lock"]) for item in decisions),
                "exact_expected_tail_with_accepted_header": sum(bool(item["expected_tail_match"]) for item in decisions),
                "exact_expected_frame_with_accepted_header_and_crc": sum(bool(item["exact_frame_match"]) for item in decisions),
            }

        groups.append({
            "group": group,
            "matched_pairs": len(group_pairs),
            "fixed_clock": {
                "active": summarize("fixed_clock_header_only", "active"),
                "off": summarize("fixed_clock_header_only", "off"),
            },
            "state_response": {
                "active": summarize("state_response_header_only", "active"),
                "off": summarize("state_response_header_only", "off"),
            },
            "new_active_exact_frame_rescues": sum(bool(row["state_response_new_active_exact_frame_rescue"])
                                                    for row in group_pairs),
            "matched_off_crc_valid_false_accepts": sum(bool(row["state_response_off_crc_valid_false_accept"])
                                                        for row in group_pairs),
        })
    _stable_compare(groups, receipt["groups"], "$.groups")

    baseline_exact = sum(bool(row["fixed_clock_header_only"]["exact_frame_match"])
                         for row in actual_records if row["role"] == "active")
    candidate_exact = sum(bool(row["state_response_header_only"]["exact_frame_match"])
                          for row in actual_records if row["role"] == "active")
    rescues = sum(bool(row["state_response_new_active_exact_frame_rescue"]) for row in pairs)
    off_crc = sum(bool(row["state_response_off_crc_valid_false_accept"]) for row in pairs)
    expected_outcome = "PASS" if rescues > 0 and off_crc == 0 else "FAIL"
    decision = receipt["decision"]
    for key, value in {
        "fixed_baseline_active_exact_frames": baseline_exact,
        "state_response_active_exact_frames": candidate_exact,
        "new_active_exact_frame_rescues": rescues,
        "state_response_matched_off_crc_valid_accepts": off_crc,
        "outcome": expected_outcome,
    }.items():
        if decision.get(key) != value:
            raise VerificationError(f"decision mismatch for {key}: {decision.get(key)!r} != {value!r}")
    return receipt


def _self_test() -> dict[str, Any]:
    frame = [0x55, 0xD3, 0x01, 0xA5, 0xF5]
    bits = _bits(frame)
    sample_rate = 1000.0
    period = sample_rate * SYMBOL_SECONDS * 1.01
    start = 35
    tau = 0.25
    count = math.ceil(start + FRAME_SYMBOLS * period + 40)
    alpha = math.exp(-1.0 / (tau * period))
    state = float(bits[0])
    samples: list[float] = []
    for index in range(count):
        relative = index - start
        symbol = math.floor(relative / period) if relative >= 0 else -1
        input_bit = bits[symbol] if 0 <= symbol < len(bits) else bits[0]
        state = input_bit + alpha * (state - input_bit)
        samples.append(100.0 + 3.0 * state)
    decoded = _state_response_receiver(samples, sample_rate)
    scored = _score(decoded, "55d301a5f5")
    if not decoded["header_accepted"] or not scored["exact_frame_match"]:
        raise VerificationError("synthetic one-pole known frame was not recovered")
    transformed = _state_response_receiver([2.5 * value + 700.0 for value in samples], sample_rate)
    if (not transformed["header_accepted"] or transformed["decoded_hex"] != decoded["decoded_hex"]
            or transformed["response_time_symbols"] != decoded["response_time_symbols"]):
        raise VerificationError("positive affine transformation changed synthetic one-pole decisions")
    flat = _state_response_receiver([42.0] * 512, sample_rate)
    if flat["result"] != "NO_POSITIVE_HEADER_FIT":
        raise VerificationError("flat input should have no positive header fit")
    return {"status": "PASS", "checks": 3}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_root", type=Path, help="read-only source tree containing pinned evidence paths")
    parser.add_argument("lab_root", type=Path, help="PR #22 checkout")
    parser.add_argument("receipt", type=Path, help="generated state-response receipt")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        print(json.dumps(_self_test(), indent=2))
    _verify_receipt(args.lab_root, args.data_root, args.receipt)
    print("PASS: independent Python oracle verified 18 pinned E4 records, sidecars, model fits and receipt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
