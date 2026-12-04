"""Independent standard-library oracle for E4/CF32 innovation specificity.

This reads only the pinned offline Board A corpus. It independently verifies
the plan, manifest, schedule, bindings, source controls, sidecars, metadata,
raw hashes and counts before recomputing the fixed-lag first-difference
statistics. It contains no serial, firmware, seed or RF operations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import statistics
import struct
import sys
from typing import Any


ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT_REL = "research/receiver-inference-002/e4_iq_innovation_specificity.mjs"
ORACLE_REL = "research/receiver-inference-002/e4_iq_innovation_specificity_oracle.py"
MANIFEST_REL = (
    "evidence/physical/receiver-inference-002/"
    "e4-holdout-20261203T0732Z/capture/capture-manifest.final.json"
)
PLAN_REL = "research/receiver-inference-002/e4-prospective-holdout-plan.json"
MANIFEST_SHA256 = "e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5"
PLAN_SHA256 = "b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf"
SCHEDULE_SHA256 = "1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9"
EXPECTED_RECORDS = 36
EXPECTED_PAIRS = 18
E4_COUNT = 1024
IQ_COUNT = 4096
STRIDE = 4
LAGS = (0, 1, 4, 16, 64)
SCHEMA = "sdr8266-e4-iq-innovation-specificity-v1"
PARITY_SCHEMA = "sdr8266-e4-iq-innovation-specificity-oracle-check-v1"
NUMERIC_TOLERANCE = 1e-12


def _fail(message: str) -> None:
    raise ValueError(message)


def _is_dict(value: Any) -> bool:
    return isinstance(value, dict)


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail("duplicate JSON key: " + key)
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    _fail("non-finite JSON number: " + value)


def _strict_json(data: bytes, label: str) -> Any:
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_no_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid UTF-8 JSON for " + label) from exc


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_path(root: pathlib.Path, relative: str) -> pathlib.Path:
    if (not isinstance(relative, str) or not relative or "\\" in relative
            or pathlib.PurePosixPath(relative).is_absolute()
            or pathlib.PureWindowsPath(relative).is_absolute()
            or ".." in pathlib.PurePosixPath(relative).parts
            or "" in pathlib.PurePosixPath(relative).parts):
        _fail("unsafe repository-relative path")
    root_real = root.resolve(strict=True)
    candidate = root_real.joinpath(*pathlib.PurePosixPath(relative).parts)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError("missing input file: " + relative) from exc
    try:
        resolved.relative_to(root_real)
    except ValueError as exc:
        raise ValueError("input resolves outside repository: " + relative) from exc
    if not resolved.is_file():
        _fail("input is not a file: " + relative)
    return resolved


def _read_bytes(root: pathlib.Path, relative: str, expected_hash: str, label: str) -> tuple[bytes, str]:
    if not isinstance(expected_hash, str) or len(expected_hash) != 64:
        _fail("invalid SHA-256 for " + label)
    data = _safe_path(root, relative).read_bytes()
    digest = _sha(data)
    if digest != expected_hash:
        _fail("SHA-256 mismatch for " + label + ": " + relative)
    return data, digest


def _read_json(root: pathlib.Path, relative: str, expected_hash: str, label: str) -> tuple[dict[str, Any], str]:
    data, digest = _read_bytes(root, relative, expected_hash, label)
    value = _strict_json(data, label)
    if not _is_dict(value):
        _fail("JSON object required for " + label)
    return value, digest


def _checked_ref(value: Any, label: str) -> dict[str, str]:
    if (not _is_dict(value) or not isinstance(value.get("path"), str)
            or not isinstance(value.get("sha256"), str)
            or len(value["sha256"]) != 64):
        _fail("invalid path/hash reference for " + label)
    return {"path": value["path"], "sha256": value["sha256"]}


def _read_named_json(root: pathlib.Path, parent_path: str, name: Any,
                     expected_hash: Any, label: str) -> tuple[dict[str, Any], str, str]:
    if (not isinstance(name, str) or not name or "/" in name or "\\" in name
            or name in (".", "..")):
        _fail("expected a simple evidence filename for " + label)
    relative = str(pathlib.PurePosixPath(parent_path).parent / name)
    value, digest = _read_json(root, relative, expected_hash, label)
    return value, digest, relative


def _same(left: Any, right: Any) -> bool:
    return left == right


def _require(actual: Any, expected: Any, label: str) -> None:
    if actual != expected:
        _fail(label + " mismatch")


def _validate_dataset(root: pathlib.Path) -> dict[str, Any]:
    plan, plan_digest = _read_json(root, PLAN_REL, PLAN_SHA256, "frozen plan")
    manifest, manifest_digest = _read_json(root, MANIFEST_REL, MANIFEST_SHA256, "final manifest")
    schedule = plan.get("schedule")
    if (plan.get("schema") != "sdr8266-e4-prospective-holdout-plan-v1"
            or not isinstance(schedule, list) or len(schedule) != EXPECTED_RECORDS
            or plan.get("schedule_sha256") != SCHEDULE_SHA256):
        _fail("frozen plan or schedule identity mismatch")
    schedule_bytes = json.dumps(schedule, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if _sha(schedule_bytes) != SCHEDULE_SHA256:
        _fail("frozen plan schedule digest mismatch")

    session = manifest.get("session")
    if (manifest.get("schema") != "sdr8266-e4-prospective-holdout-captures-v1"
            or manifest.get("claim_class") != "PHYSICAL" or manifest.get("result") != "PASS"
            or manifest.get("plan_sha256") != PLAN_SHA256
            or manifest.get("schedule_sha256") != SCHEDULE_SHA256
            or not isinstance(manifest.get("records"), list)
            or len(manifest["records"]) != EXPECTED_RECORDS
            or not _is_dict(session)
            or session.get("receiver_board") != "Board A"
            or session.get("original_images_restored_and_read_back") is not True
            or session.get("postrun_all_radios_off") is not True):
        _fail("manifest identity, completed result or restoration mismatch")
    geometry = session.get("geometry")
    if (not _is_dict(geometry) or geometry.get("antenna_center_spacing_cm") != 31
            or geometry.get("pcb_edge_gap_cm") != 29):
        _fail("manifest does not match the confirmed 31 cm / 29 cm geometry")
    protocol_geometry = plan.get("fixed_protocol", {}).get("geometry", {})
    if (protocol_geometry.get("antenna_center_spacing_cm") != 31
            or protocol_geometry.get("pcb_edge_gap_cm") != 29
            or protocol_geometry.get("antenna_traces_same_direction") is not True):
        _fail("pinned plan geometry mismatch")
    design = plan.get("design", {})
    if (design.get("profiles") != [0, 1, 2] or design.get("blocks") != [1, 2, 3, 4, 5, 6]
            or design.get("matched_pairs") != EXPECTED_PAIRS
            or design.get("captures") != EXPECTED_RECORDS):
        _fail("pinned plan balance mismatch")

    planned_by_id: dict[str, dict[str, Any]] = {}
    for planned in schedule:
        if (not _is_dict(planned) or not isinstance(planned.get("capture_id"), str)
                or planned["capture_id"] in planned_by_id):
            _fail("duplicate or malformed schedule row")
        planned_by_id[planned["capture_id"]] = planned
    manifest_by_id: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(manifest["records"]):
        if (not _is_dict(row) or not isinstance(row.get("capture_id"), str)
                or row["capture_id"] in manifest_by_id):
            _fail("duplicate or malformed manifest row")
        planned = schedule[index]
        if row["capture_id"] != planned["capture_id"]:
            _fail("manifest order differs from frozen schedule")
        for key in ("sequence", "capture_id", "pair_id", "block", "pair_index_in_block",
                    "profile", "role", "active_first", "expected_frame_hex"):
            if row.get(key) != planned.get(key):
                _fail("plan/manifest row identity mismatch at " + key)
        manifest_by_id[row["capture_id"]] = row
    if len(planned_by_id) != EXPECTED_RECORDS or len(manifest_by_id) != EXPECTED_RECORDS:
        _fail("expected exactly 36 unique schedule and capture identities")
    return {
        "plan": plan,
        "manifest": manifest,
        "manifest_by_id": manifest_by_id,
        "plan_ref": {"path": PLAN_REL, "sha256": plan_digest},
        "manifest_ref": {"path": MANIFEST_REL, "sha256": manifest_digest},
        "schedule_sha256": SCHEDULE_SHA256,
        "geometry": {
            "antenna_center_spacing_cm": geometry["antenna_center_spacing_cm"],
            "pcb_edge_gap_cm": geometry["pcb_edge_gap_cm"],
        },
    }


def _pearson(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        _fail("Pearson input length mismatch")
    if not all(math.isfinite(value) for value in left + right):
        _fail("non-finite Pearson input")
    mean_left = math.fsum(left) / len(left)
    mean_right = math.fsum(right) / len(right)
    ss_left = math.fsum((value - mean_left) ** 2 for value in left)
    ss_right = math.fsum((value - mean_right) ** 2 for value in right)
    cross = math.fsum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    if ss_left <= 0 or ss_right <= 0:
        _fail("constant first-difference series")
    value = cross / math.sqrt(ss_left * ss_right)
    if not math.isfinite(value) or abs(value) >= 1:
        _fail("correlation is not finite and invertible")
    return value


def _median(values: list[float]) -> float:
    if not values:
        _fail("median requires values")
    return statistics.median(values)


def analyze_innovation_logs(log_e4: list[float], log_power: list[float]) -> dict[str, Any]:
    if (len(log_e4) != E4_COUNT or len(log_power) != E4_COUNT
            or not all(math.isfinite(value) for value in log_e4 + log_power)):
        _fail("innovation inputs must be 1,024 finite paired log samples")
    delta_e4 = [log_e4[index + 1] - log_e4[index] for index in range(E4_COUNT - 1)]
    delta_power = [log_power[index + 1] - log_power[index] for index in range(E4_COUNT - 1)]
    rows: list[dict[str, Any]] = []
    for lag in LAGS:
        count = len(delta_e4) - lag
        value = _pearson(delta_e4[:count], delta_power[lag:lag + count])
        rows.append({
            "lag_e4_samples": lag,
            "lag_cf32_samples": STRIDE * lag,
            "paired_difference_count": count,
            "pearson_r": value,
            "fisher_z": math.atanh(value),
        })
    shifted_median = _median([row["fisher_z"] for row in rows[1:]])
    return {
        "lag_correlations": rows,
        "shifted_fisher_z_median": shifted_median,
        "specificity_score": rows[0]["fisher_z"] - shifted_median,
    }


def _check_status_info(status: Any, alias: str, label: str) -> None:
    if (not _is_dict(status) or status.get("result") != "PASS"
            or status.get("claim_class") != "PHYSICAL" or status.get("device_alias") != alias
            or status.get("radio_off_verified") is not True
            or not _is_dict(status.get("firmware"))
            or status["firmware"].get("radio") != "off"):
        _fail(label + " is not a matching radio-off status")


def _validate_source_state(source: dict[str, Any], planned: dict[str, Any], capture_id: str) -> None:
    if (source.get("schema") != "sdr8266-e4-holdout-row-source-state-v1"
            or source.get("claim_class") != "PHYSICAL" or source.get("result") != "PASS"
            or source.get("capture_id") != capture_id or source.get("role") != planned["role"]
            or source.get("device_alias") != "Board B" or source.get("sequence") != planned["sequence"]):
        _fail("source-state identity mismatch for " + capture_id)
    _check_status_info(source.get("pre_info"), "Board B", capture_id + " source pre-info")
    _check_status_info(source.get("post_info"), "Board B", capture_id + " source post-info")
    if source.get("stop_verified") is not True or source.get("estop_command_sent") is not False:
        _fail("source stop/emergency-stop status mismatch for " + capture_id)
    if planned["role"] == "active":
        if (source.get("phase") != "post_active" or source.get("start_command_sent") is not True
                or source.get("start_verified") is not True or source.get("tx_start_count") != 1
                or source.get("frame_complete_verified") is not True
                or source.get("frame_hex") != planned["expected_frame_hex"]
                or source.get("frame_profile_id") != planned["profile"]):
            _fail("active source controls mismatch for " + capture_id)
    elif (source.get("phase") != "off_capture" or source.get("start_command_sent") is not False
          or source.get("start_verified") is not False or source.get("tx_start_count") != 0
          or source.get("frame_complete_verified") is not False
          or source.get("frame_hex") is not None or source.get("frame_profile_id") is not None):
        _fail("off source controls mismatch for " + capture_id)


def _validate_idle(status: Any, capture_id: str, phase: str) -> None:
    _check_status_info(status, "Board C", capture_id + " idle " + phase)


def _analyze_capture(root: pathlib.Path, row: dict[str, Any], planned: dict[str, Any],
                     plan_sha256: str) -> dict[str, Any]:
    raw_ref = _checked_ref(row.get("raw"), "E4 raw")
    e4_raw, _ = _read_bytes(root, raw_ref["path"], raw_ref["sha256"], row["capture_id"] + " E4 raw")
    if len(e4_raw) != E4_COUNT * 4:
        _fail("E4 raw byte count mismatch for " + row["capture_id"])
    e4_values = [float(item[0]) for item in struct.iter_unpack("<I", e4_raw)]

    sidecar_ref = _checked_ref(row.get("sidecar"), "capture sidecar")
    sidecar, sidecar_sha = _read_json(
        root, sidecar_ref["path"], sidecar_ref["sha256"], row["capture_id"] + " capture sidecar")
    e4_meta_ref = _checked_ref(row.get("metadata"), "E4 metadata")
    e4_meta, e4_meta_sha = _read_json(
        root, e4_meta_ref["path"], e4_meta_ref["sha256"], row["capture_id"] + " E4 metadata")
    binding_ref = _checked_ref(row.get("binding"), "capture binding")
    binding, _ = _read_json(
        root, binding_ref["path"], binding_ref["sha256"], row["capture_id"] + " capture binding")
    source_ref = _checked_ref(row.get("source_state"), "source-state receipt")
    source, _ = _read_json(
        root, source_ref["path"], source_ref["sha256"], row["capture_id"] + " source state")

    if (binding.get("schema") != "sdr8266-e4-prospective-capture-binding-v1"
            or binding.get("claim_class") != "PHYSICAL" or binding.get("plan_sha256") != plan_sha256
            or binding.get("capture_id") != row["capture_id"]
            or binding.get("pair_id") != planned["pair_id"]
            or binding.get("profile") != planned["profile"] or binding.get("role") != planned["role"]
            or binding.get("block") != planned["block"]
            or binding.get("sequence") != planned["sequence"]
            or binding.get("active_first") is not planned["active_first"]
            or binding.get("expected_frame_hex") != planned["expected_frame_hex"]
            or binding.get("receiver_alias") != "Board A" or binding.get("source_alias") != "Board B"
            or not _same(binding.get("raw"), raw_ref)
            or not _same(binding.get("metadata"), e4_meta_ref)
            or not _same(binding.get("sidecar"), sidecar_ref)
            or not _same(binding.get("source_state"), source_ref)):
        _fail("capture binding differs from schedule/manifest for " + row["capture_id"])

    holdout = sidecar.get("e4_holdout")
    e4_series = sidecar.get("e4_series")
    receiver = sidecar.get("receiver_preparation")
    if (sidecar.get("claim_class") != "PHYSICAL" or sidecar.get("result") != "PASS"
            or sidecar.get("device_alias") != "Board A" or sidecar.get("channel") != 1
            or sidecar.get("sample_decimation") != 16 or sidecar.get("window_k") != 11
            or sidecar.get("requested_samples") != IQ_COUNT
            or sidecar.get("received_samples") != IQ_COUNT
            or not _is_dict(receiver) or receiver.get("readback_verified") is not True
            or receiver.get("gain_profile") != "sp8esa-rf0-vga0"
            or receiver.get("rf_gain_code") != 0 or receiver.get("vga_gain_code") != 0
            or receiver.get("pll_offset_units") != 0
            or not _is_dict(holdout) or holdout.get("capture_id") != row["capture_id"]
            or holdout.get("pair_id") != planned["pair_id"]
            or holdout.get("profile") != planned["profile"] or holdout.get("role") != planned["role"]
            or holdout.get("block") != planned["block"] or holdout.get("sequence") != planned["sequence"]
            or holdout.get("active_first") is not planned["active_first"]
            or not _is_dict(e4_series) or e4_series.get("sample_count") != E4_COUNT
            or e4_series.get("sample_stride") != STRIDE
            or e4_series.get("raw_file") != pathlib.PurePosixPath(raw_ref["path"]).name
            or e4_series.get("raw_sha256") != raw_ref["sha256"]
            or e4_series.get("metadata_file") != pathlib.PurePosixPath(e4_meta_ref["path"]).name
            or e4_series.get("metadata_sha256") != e4_meta_ref["sha256"]):
        _fail("capture sidecar/settings mismatch for " + row["capture_id"])
    if (e4_meta.get("format") != "SDR8266-E4U32-v1"
            or e4_meta.get("endianness") != "little"
            or e4_meta.get("register") != "0x600005E4"
            or e4_meta.get("sample_count") != E4_COUNT
            or e4_meta.get("sample_decimation") != 16
            or e4_meta.get("iq_sample_stride") != STRIDE
            or e4_meta.get("raw_file") != pathlib.PurePosixPath(raw_ref["path"]).name
            or e4_meta.get("raw_sha256") != raw_ref["sha256"]
            or e4_meta.get("paired_iq_file") != sidecar.get("complex_file")
            or e4_meta.get("device_alias") != "Board A"
            or e4_meta.get("estimator_channel") != 1):
        _fail("E4 metadata mismatch for " + row["capture_id"])

    complex_name = sidecar.get("complex_file")
    if (not isinstance(complex_name, str) or not complex_name
            or "/" in complex_name or "\\" in complex_name):
        _fail("invalid CF32 raw filename for " + row["capture_id"])
    cf32_rel = str(pathlib.PurePosixPath(sidecar_ref["path"]).parent / complex_name)
    cf32_raw, cf32_sha = _read_bytes(root, cf32_rel, sidecar.get("complex_sha256"),
                                     row["capture_id"] + " CF32 raw")
    if len(cf32_raw) != IQ_COUNT * 8:
        _fail("CF32 raw byte count mismatch for " + row["capture_id"])
    cf32_meta, cf32_meta_sha, cf32_meta_rel = _read_named_json(
        root, sidecar_ref["path"], sidecar.get("metadata_file"),
        sidecar.get("metadata_sha256"), row["capture_id"] + " CF32 metadata")
    receiver_cf32 = cf32_meta.get("receiver_preparation")
    if (sidecar.get("complex_file") != pathlib.PurePosixPath(cf32_rel).name
            or cf32_meta.get("format") != "complex-f32-le-interleaved-iq"
            or cf32_meta.get("sample_count") != IQ_COUNT
            or cf32_meta.get("sample_decimation") != 16
            or cf32_meta.get("iq_order") != "I,Q"
            or cf32_meta.get("claim_class") != "PHYSICAL"
            or cf32_meta.get("device_alias") != "Board A"
            or cf32_meta.get("estimator_channel") != 1
            or cf32_meta.get("estimator_window_k") != 11
            or cf32_meta.get("e4_series_stride") != STRIDE
            or cf32_meta.get("requested_pll_offset_units") != 0
            or not _is_dict(receiver_cf32)
            or receiver_cf32.get("readback_verified") is not True
            or receiver_cf32.get("gain_profile") != "sp8esa-rf0-vga0"
            or e4_meta.get("paired_iq_file") != sidecar.get("complex_file")
            or sidecar.get("metadata_file") != pathlib.PurePosixPath(cf32_meta_rel).name
            or sidecar.get("metadata_sha256") != cf32_meta_sha):
        _fail("CF32 metadata/pairing mismatch for " + row["capture_id"])

    _validate_source_state(source, planned, row["capture_id"])
    _validate_idle(row.get("idle_board_pre_info"), row["capture_id"], "pre")
    _validate_idle(row.get("idle_board_post_info"), row["capture_id"], "post")

    log_e4 = [math.log1p(value) for value in e4_values]
    cf32_values = list(struct.iter_unpack("<ff", cf32_raw))
    if len(cf32_values) != IQ_COUNT:
        _fail("CF32 decoded sample count mismatch")
    log_power: list[float] = []
    for index in range(E4_COUNT):
        real, imag = cf32_values[STRIDE * index]
        power = real * real + imag * imag
        if not math.isfinite(real) or not math.isfinite(imag) or not math.isfinite(power):
            _fail("non-finite CF32 sample/power for " + row["capture_id"])
        log_power.append(math.log1p(power))
    analysis = analyze_innovation_logs(log_e4, log_power)
    return {
        "sequence": planned["sequence"],
        "capture_id": planned["capture_id"],
        "pair_id": planned["pair_id"],
        "block": planned["block"],
        "pair_index_in_block": planned["pair_index_in_block"],
        "profile": planned["profile"],
        "role": planned["role"],
        "active_first": planned["active_first"],
        "expected_frame_hex": planned["expected_frame_hex"],
        **analysis,
        "inputs": {
            "e4_raw": {"path": raw_ref["path"], "sha256": raw_ref["sha256"],
                       "byte_count": len(e4_raw)},
            "cf32_raw": {"path": cf32_rel, "sha256": cf32_sha, "byte_count": len(cf32_raw)},
            "capture_sidecar": {"path": sidecar_ref["path"], "sha256": sidecar_sha},
            "e4_metadata": {"path": e4_meta_ref["path"], "sha256": e4_meta_sha},
            "cf32_metadata": {"path": cf32_meta_rel, "sha256": cf32_meta_sha},
            "capture_binding": {"path": binding_ref["path"], "sha256": binding_ref["sha256"]},
            "source_state": {"path": source_ref["path"], "sha256": source_ref["sha256"]},
        },
    }


def _pair_records(records: list[dict[str, Any]], schedule: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {row["capture_id"]: row for row in records}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in schedule:
        grouped.setdefault(row["pair_id"], []).append(row)
    if len(grouped) != EXPECTED_PAIRS:
        _fail("expected exactly 18 scheduled pairs")
    pairs = []
    for pair_id, members in grouped.items():
        if len(members) != 2:
            _fail("scheduled pair must contain exactly two rows: " + pair_id)
        active_plan = next((row for row in members if row["role"] == "active"), None)
        off_plan = next((row for row in members if row["role"] == "off"), None)
        if (active_plan is None or off_plan is None
                or active_plan["profile"] != off_plan["profile"]
                or active_plan["block"] != off_plan["block"]
                or active_plan["active_first"] is not off_plan["active_first"]
                or active_plan["pair_index_in_block"] != off_plan["pair_index_in_block"]):
            _fail("invalid active/off schedule pair: " + pair_id)
        active = by_id.get(active_plan["capture_id"])
        off = by_id.get(off_plan["capture_id"])
        if active is None or off is None:
            _fail("missing analyzed record for scheduled pair: " + pair_id)
        pairs.append({
            "pair_id": pair_id,
            "profile": active["profile"],
            "block": active["block"],
            "pair_index_in_block": active["pair_index_in_block"],
            "active_first": active["active_first"],
            "active_capture_id": active["capture_id"],
            "off_capture_id": off["capture_id"],
            "active_specificity_score": active["specificity_score"],
            "off_specificity_score": off["specificity_score"],
            "active_minus_off_specificity_score": active["specificity_score"] - off["specificity_score"],
        })
    return sorted(pairs, key=lambda row: (row["profile"], row["block"], row["pair_index_in_block"]))


def _summarize(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    if not pairs:
        return {
            "matched_pair_count": 0, "active_mean_specificity_score": None,
            "active_median_specificity_score": None, "off_mean_specificity_score": None,
            "off_median_specificity_score": None, "mean_active_minus_off": None,
            "median_active_minus_off": None, "minimum_active_minus_off": None,
            "maximum_active_minus_off": None, "summary_scope": "Descriptive only; no inferential test.",
        }
    active = [row["active_specificity_score"] for row in pairs]
    off = [row["off_specificity_score"] for row in pairs]
    differences = [row["active_minus_off_specificity_score"] for row in pairs]
    return {
        "matched_pair_count": len(pairs),
        "active_mean_specificity_score": math.fsum(active) / len(active),
        "active_median_specificity_score": _median(active),
        "off_mean_specificity_score": math.fsum(off) / len(off),
        "off_median_specificity_score": _median(off),
        "mean_active_minus_off": math.fsum(differences) / len(differences),
        "median_active_minus_off": _median(differences),
        "minimum_active_minus_off": min(differences),
        "maximum_active_minus_off": max(differences),
        "summary_scope": "Descriptive only; no inferential test.",
    }


def _build_summaries(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    by_profile = [
        {"profile": profile, **_summarize([row for row in pairs if row["profile"] == profile])}
        for profile in (0, 1, 2)
    ]
    by_block = [
        {"block": block, **_summarize([row for row in pairs if row["block"] == block])}
        for block in (1, 2, 3, 4, 5, 6)
    ]
    by_cell = [
        {"profile": profile, "block": block, **_summarize([
            row for row in pairs if row["profile"] == profile and row["block"] == block
        ])}
        for profile in (0, 1, 2) for block in (1, 2, 3, 4, 5, 6)
    ]
    return {
        "overall": _summarize(pairs),
        "by_profile": by_profile,
        "by_block": by_block,
        "by_profile_and_block": by_cell,
    }


def _source_hash(root: pathlib.Path, relative: str, label: str) -> dict[str, str]:
    return {"path": relative, "sha256": _sha(_safe_path(root, relative).read_bytes()), "label": label}


def run_oracle(root: pathlib.Path = ROOT) -> dict[str, Any]:
    root = root.resolve(strict=True)
    verified = _validate_dataset(root)
    plan = verified["plan"]
    records = [
        _analyze_capture(root, verified["manifest_by_id"][planned["capture_id"]],
                         planned, verified["plan_ref"]["sha256"])
        for planned in plan["schedule"]
    ]
    pairs = _pair_records(records, plan["schedule"])
    profiles = sorted({row["profile"] for row in pairs})
    blocks = sorted({row["block"] for row in pairs})
    if (len(pairs) != EXPECTED_PAIRS or profiles != [0, 1, 2] or blocks != [1, 2, 3, 4, 5, 6]
            or any(sum(row["profile"] == p for row in pairs) != 6 for p in profiles)
            or any(sum(row["block"] == b for row in pairs) != 3 for b in blocks)):
        _fail("scheduled pair balance is not 3 profiles × 6 blocks")
    return {
        "schema": SCHEMA,
        "status": "PASS",
        "claim_class": "RETROSPECTIVE_EXPLORATORY",
        "hardware_accessed": False,
        "radio_emission": False,
        "physical_operations": "NOT_RUN_IN_THIS_ANALYSIS",
        "inference": "Descriptive paired summaries only; no p-values, assignment tests, confidence intervals, or lag selection are computed.",
        "interpretation_boundary": "This measures first-difference association between two paired estimator outputs in one Board A session. It cannot establish register semantics, calibrated RF power, independent RF observations, or message recovery.",
        "method": {
            "input_pairing": "e[n]=log1p(E4[n]); p[n]=log1p(I[4n]^2+Q[4n]^2), using metadata-pinned stride 4",
            "transform": "delta_e[n]=e[n+1]-e[n]; delta_p[n]=p[n+1]-p[n], for n=0..1022",
            "fixed_positive_lags_e4_samples": list(LAGS),
            "equivalent_fixed_cf32_offsets": [STRIDE * lag for lag in LAGS],
            "correlation": "r(k)=corr(delta_e[n],delta_p[n+k]) over the valid overlap; Fisher z=atanh(r)",
            "specificity_score": "S=atanh(r(0))-median(atanh(r(1)),atanh(r(4)),atanh(r(16)),atanh(r(64)))",
            "matched_statistic": "Per scheduled pair: S_active-S_off; report descriptive mean, median, minimum and maximum overall and by profile/block.",
            "counts": {
                "captures": EXPECTED_RECORDS,
                "matched_pairs": EXPECTED_PAIRS,
                "samples_per_series": E4_COUNT,
                "base_iq_stride": STRIDE,
                "differences_at_zero_lag": E4_COUNT - 1,
                "differences_by_lag": [
                    {"lag_e4_samples": lag, "count": E4_COUNT - 1 - lag} for lag in LAGS
                ],
            },
            "analysis_status": "Retrospective method selected after inspection of the Board A corpus; descriptive only.",
        },
        "inputs": {
            "final_manifest": verified["manifest_ref"],
            "plan": verified["plan_ref"],
            "schedule_sha256": verified["schedule_sha256"],
            "capture_count": len(records),
            "matched_pair_count": len(pairs),
            "geometry": verified["geometry"],
            "hash_validation": "Plan, schedule, manifest, capture bindings, source-state receipts, sidecars, E4/CF32 metadata, and all E4/CF32 raw streams were independently checked by this implementation.",
        },
        "source_hashes": [
            _source_hash(root, SCRIPT_REL, "Node implementation"),
            _source_hash(root, ORACLE_REL, "independent Python oracle"),
        ],
        "records": records,
        "pairs": pairs,
        "summaries": _build_summaries(pairs),
    }


def _rng(seed: int):
    state = seed & 0xFFFFFFFF

    def next_value() -> float:
        nonlocal state
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        return state / 4294967296.0

    return next_value


def _cumulative(values: list[float]) -> list[float]:
    result = []
    total = 0.0
    for value in values:
        total += value
        result.append(total)
    return result


def run_synthetic_controls() -> dict[str, Any]:
    count = E4_COUNT
    slow_e_rng = _rng(0x51E4A001)
    slow_p_rng = _rng(0x51CF3202)

    def envelope(index: int) -> float:
        return (0.6 * math.sin((2 * math.pi * index) / 7000)
                + 0.23 * math.cos((2 * math.pi * index) / 4200)
                + 0.11 * math.sin((2 * math.pi * index) / 1300))

    slow_log_e = [8 + envelope(i) + (slow_e_rng() - 0.5) * 0.0001 for i in range(count)]
    slow_log_p = [8 + envelope(i) + (slow_p_rng() - 0.5) * 0.0001 for i in range(count)]
    slow = analyze_innovation_logs(slow_log_e, slow_log_p)
    if not (slow["specificity_score"] < 0.4
            and slow["lag_correlations"][0]["pearson_r"] > 0.7
            and slow["lag_correlations"][4]["pearson_r"] > 0.7):
        _fail("slow common-envelope control failed")

    shared_rng = _rng(0xA11E4)
    noise_e_rng = _rng(0x111E4)
    noise_p_rng = _rng(0x222CF32)
    common_steps = [(shared_rng() - 0.5) * 0.08 for _ in range(count - 1)]
    e_steps = [value + (noise_e_rng() - 0.5) * 0.005 for value in common_steps]
    p_steps = [value + (noise_p_rng() - 0.5) * 0.005 for value in common_steps]
    fast_log_e = [8] + [8 + value for value in _cumulative(e_steps)]
    fast_log_p = [8] + [8 + value for value in _cumulative(p_steps)]
    fast = analyze_innovation_logs(fast_log_e, fast_log_p)
    if not (fast["lag_correlations"][0]["pearson_r"] > 0.98
            and fast["specificity_score"] > 1.5):
        _fail("exact-aligned fast-innovation control failed")

    delayed_e_rng = _rng(0x4D1E4)
    delayed_p_rng = _rng(0x4D2CF32)
    delayed_noise_rng = _rng(0x4D3E4)
    delta_e = [(delayed_e_rng() - 0.5) * 0.08 for _ in range(count - 1)]
    delta_p = [(delayed_p_rng() - 0.5) * 0.08 for _ in range(count - 1)]
    for index in range(len(delta_p) - 4):
        delta_p[index + 4] = delta_e[index] + (delayed_noise_rng() - 0.5) * 0.005
    delayed_log_e = [8] + [8 + value for value in _cumulative(delta_e)]
    delayed_log_p = [8] + [8 + value for value in _cumulative(delta_p)]
    known_delay = analyze_innovation_logs(delayed_log_e, delayed_log_p)
    delayed_zero = known_delay["lag_correlations"][0]["pearson_r"]
    delayed_four = next(row["pearson_r"] for row in known_delay["lag_correlations"]
                        if row["lag_e4_samples"] == 4)
    other_delayed_lags = [
        row["pearson_r"] for row in known_delay["lag_correlations"]
        if row["lag_e4_samples"] != 4
    ]
    if not (abs(delayed_zero) < 0.15 and delayed_four > 0.98
            and delayed_four > max(other_delayed_lags) + 0.5):
        _fail("known four-sample positive-delay control failed")

    independent_e_rng = _rng(0x1E4A11CE)
    independent_p_rng = _rng(0xCF320ABC)
    independent_log_e = [8] + [8 + value for value in _cumulative([
        (independent_e_rng() - 0.5) * 0.08 for _ in range(count - 1)
    ])]
    independent_log_p = [8] + [8 + value for value in _cumulative([
        (independent_p_rng() - 0.5) * 0.08 for _ in range(count - 1)
    ])]
    independent = analyze_innovation_logs(independent_log_e, independent_log_p)
    max_abs = max(abs(row["pearson_r"]) for row in independent["lag_correlations"])
    if not (max_abs < 0.15 and abs(independent["specificity_score"]) < 0.15):
        _fail("independent-stream control exceeded fixed tolerance")
    return {
        "status": "PASS",
        "fixed_lags_e4_samples": list(LAGS),
        "slow_shared_envelope_independent_innovations": {
            "status": "PASS",
            "lag_correlations": slow["lag_correlations"],
            "specificity_score": slow["specificity_score"],
        },
        "exact_aligned_fast_innovations": {
            "status": "PASS",
            "lag_correlations": fast["lag_correlations"],
            "specificity_score": fast["specificity_score"],
        },
        "known_four_sample_positive_delay": {
            "status": "PASS",
            "lag_correlations": known_delay["lag_correlations"],
            "specificity_score": known_delay["specificity_score"],
            "zero_lag_near_zero": abs(delayed_zero) < 0.15,
            "registered_lag_four_strongest": delayed_four > max(other_delayed_lags) + 0.5,
        },
        "independent_streams": {
            "status": "PASS",
            "lag_correlations": independent["lag_correlations"],
            "specificity_score": independent["specificity_score"],
            "maximum_absolute_correlation": max_abs,
        },
    }


def _compare(left: Any, right: Any, label: str) -> int:
    if isinstance(left, bool) or isinstance(right, bool):
        if type(left) is not type(right) or left != right:
            _fail("Node/Python parity mismatch at " + label)
        return 0
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        if not math.isfinite(float(left)) or not math.isfinite(float(right)):
            _fail("non-finite Node/Python value at " + label)
        if not math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=NUMERIC_TOLERANCE):
            _fail("Node/Python numeric parity mismatch at " + label)
        return 1
    if type(left) is not type(right):
        _fail("Node/Python type parity mismatch at " + label)
    if isinstance(left, dict):
        if left.keys() != right.keys():
            _fail("Node/Python field parity mismatch at " + label)
        return sum(_compare(left[key], right[key], label + "." + key) for key in left)
    if isinstance(left, list):
        if len(left) != len(right):
            _fail("Node/Python list length parity mismatch at " + label)
        return sum(_compare(a, b, label + "[" + str(i) + "]") for i, (a, b) in enumerate(zip(left, right)))
    if left != right:
        _fail("Node/Python value parity mismatch at " + label)
    return 0


def validate_node_report(root: pathlib.Path, report_path: pathlib.Path) -> dict[str, Any]:
    root = root.resolve(strict=True)
    report_bytes = report_path.read_bytes()
    node_report = _strict_json(report_bytes, "Node report")
    if not _is_dict(node_report):
        _fail("Node report root must be an object")
    python_report = run_oracle(root)
    numeric_fields = _compare(node_report, python_report, "report")
    return {
        "schema": PARITY_SCHEMA,
        "status": "PASS",
        "claim_class": "RETROSPECTIVE_EXPLORATORY",
        "node_report_sha256": _sha(report_bytes),
        "numeric_fields_compared": numeric_fields,
        "capture_count": EXPECTED_RECORDS,
        "matched_pair_count": EXPECTED_PAIRS,
        "absolute_numeric_tolerance": NUMERIC_TOLERANCE,
        "independent_raw_hash_validation": True,
        "hardware_accessed": False,
        "radio_emission": False,
    }


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--node-report", type=pathlib.Path)
    options = parser.parse_args()
    if options.self_test:
        result = run_synthetic_controls()
    elif options.node_report is not None:
        result = validate_node_report(ROOT, options.node_report)
    else:
        result = run_oracle()
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        _main()
    except (OSError, ValueError, KeyError, TypeError, struct.error) as exc:
        print("innovation-specificity oracle: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
