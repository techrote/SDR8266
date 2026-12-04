"""Independent standard-library oracle for the post-hoc E4/CF32 replay."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import pathlib
import statistics
import struct
import sys
from typing import Any, Iterable


REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
MANIFEST_REL = (
    "evidence/physical/receiver-inference-002/"
    "e4-holdout-20261203T0732Z/capture/capture-manifest.final.json"
)
PLAN_REL = "research/receiver-inference-002/e4-prospective-holdout-plan.json"
MANIFEST_SHA256 = "e45d227f3123916faf10b226dce028572fe9acd8696717a6edebcbc3c56660b5"
PLAN_SHA256 = "b99b5ad9bb196fb96f7b4df80e744ae4b48f4ea8ea9fd833818963a8502c3acf"
SCHEDULE_SHA256 = "1551360a64d63a2fcd4f68105d5ea6960cb6d426f54aca4d8d9cfab75246e5e9"
NODE_REL = "research/receiver-inference-002/e4_iq_energy_coupling_replay.mjs"
ORACLE_REL = "research/receiver-inference-002/e4_iq_energy_coupling_oracle.py"
EXPECTED_RECORDS = 36
EXPECTED_PAIRS = 18
E4_COUNT = 1024
IQ_COUNT = 4096
STRIDE = 4
PROFILES = (0, 1, 2)
BLOCKS = (1, 2, 3, 4, 5, 6)
RANDOMIZATION_TOLERANCE = 1e-12


def _fail(message: str) -> None:
    raise ValueError(message)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_file(root: pathlib.Path, relative: str) -> pathlib.Path:
    if (not isinstance(relative, str) or not relative or pathlib.PurePosixPath(relative).is_absolute()
            or pathlib.PureWindowsPath(relative).is_absolute()
            or ".." in pathlib.PurePosixPath(relative).parts
            or ".." in pathlib.PureWindowsPath(relative).parts):
        _fail("unsafe repository-relative input path")
    root_real = root.resolve(strict=True)
    candidate = root_real.joinpath(*pathlib.PurePosixPath(relative.replace("\\", "/")).parts)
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


def _read_pinned(root: pathlib.Path, relative: str, expected_sha256: str,
                 label: str) -> tuple[bytes, str]:
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        _fail("invalid SHA-256 for " + label)
    path = _safe_file(root, relative)
    data = path.read_bytes()
    digest = _sha(data)
    if digest.lower() != expected_sha256.lower():
        _fail("SHA-256 mismatch for " + label + ": " + relative)
    return data, digest


def _read_json_pinned(root: pathlib.Path, relative: str, expected_sha256: str,
                      label: str) -> tuple[dict[str, Any], str]:
    data, digest = _read_pinned(root, relative, expected_sha256, label)
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid JSON for " + label + ": " + relative) from exc
    if not isinstance(value, dict):
        _fail("JSON object required for " + label + ": " + relative)
    return value, digest


def _read_json(root: pathlib.Path, relative: str, label: str) -> tuple[dict[str, Any], str]:
    path = _safe_file(root, relative)
    data = path.read_bytes()
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid JSON for " + label + ": " + relative) from exc
    if not isinstance(value, dict):
        _fail("JSON object required for " + label + ": " + relative)
    return value, _sha(data)


def _file_ref(root: pathlib.Path, relative: str, label: str) -> dict[str, str]:
    resolved = _safe_file(root, relative)
    return {"path": pathlib.PurePosixPath(relative).as_posix(), "sha256": _sha(resolved.read_bytes()), "label": label}


def _positive_finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def _number_close(left: Any, right: Any, tolerance: float = 1e-9) -> bool:
    return (_positive_or_zero_finite(left) and _positive_or_zero_finite(right)
            and abs(float(left) - float(right)) <= tolerance)


def _positive_or_zero_finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _sha_schedule(rows: list[dict[str, Any]]) -> str:
    compact = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return _sha(compact)


def _validate_plan_and_manifest(root: pathlib.Path) -> tuple[
        dict[str, Any], dict[str, Any], str, str, dict[str, dict[str, Any]]]:
    plan, plan_digest = _read_json_pinned(root, PLAN_REL, PLAN_SHA256, "frozen plan")
    if (plan.get("schema") != "sdr8266-e4-prospective-holdout-plan-v1"
            or plan.get("schedule_sha256") != SCHEDULE_SHA256
            or _sha_schedule(plan.get("schedule")) != SCHEDULE_SHA256
            or len(plan.get("schedule", [])) != EXPECTED_RECORDS):
        _fail("frozen plan or schedule identity mismatch")

    manifest, manifest_digest = _read_json_pinned(
        root, MANIFEST_REL, MANIFEST_SHA256, "final capture manifest")
    session = manifest.get("session", {})
    geometry = session.get("geometry", {})
    if (manifest.get("schema") != "sdr8266-e4-prospective-holdout-captures-v1"
            or manifest.get("claim_class") != "PHYSICAL"
            or manifest.get("result") != "PASS"
            or manifest.get("plan_sha256") != PLAN_SHA256
            or manifest.get("schedule_sha256") != SCHEDULE_SHA256
            or len(manifest.get("records", [])) != EXPECTED_RECORDS
            or session.get("receiver_board") != "Board A"
            or session.get("original_images_restored_and_read_back") is not True
            or session.get("postrun_all_radios_off") is not True):
        _fail("final capture manifest identity/state differs from frozen holdout")
    if geometry.get("antenna_center_spacing_cm") != 31 or geometry.get("pcb_edge_gap_cm") != 29:
        _fail("manifest geometry does not match the confirmed 31 cm / 29 cm setup")

    planned_by_id: dict[str, dict[str, Any]] = {}
    for row in plan["schedule"]:
        capture_id = row.get("capture_id")
        if not isinstance(capture_id, str) or capture_id in planned_by_id:
            _fail("duplicate or invalid planned capture identity")
        planned_by_id[capture_id] = row
    manifest_by_id: dict[str, dict[str, Any]] = {}
    for row in manifest["records"]:
        capture_id = row.get("capture_id")
        if not isinstance(capture_id, str) or capture_id in manifest_by_id:
            _fail("duplicate or invalid manifest capture identity")
        manifest_by_id[capture_id] = row
    if len(planned_by_id) != EXPECTED_RECORDS or len(manifest_by_id) != EXPECTED_RECORDS:
        _fail("expected exactly 36 unique planned and captured rows")
    for capture_id, planned in planned_by_id.items():
        observed = manifest_by_id.get(capture_id)
        if observed is None:
            _fail("missing planned row in final manifest: " + capture_id)
        for key in ("capture_id", "pair_id", "profile", "role", "block",
                    "sequence", "pair_index_in_block", "active_first", "expected_frame_hex"):
            if planned.get(key) != observed.get(key):
                _fail("plan/manifest " + key + " mismatch for " + capture_id)
    return plan, manifest, plan_digest, manifest_digest, manifest_by_id


def _pearson(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or len(left) < 2:
        _fail("Pearson input size mismatch")
    if not all(math.isfinite(value) for value in left + right):
        _fail("non-finite Pearson input")
    mean_left = math.fsum(left) / len(left)
    mean_right = math.fsum(right) / len(right)
    ss_left = math.fsum((value - mean_left) ** 2 for value in left)
    ss_right = math.fsum((value - mean_right) ** 2 for value in right)
    cross = math.fsum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    if ss_left <= 0 or ss_right <= 0:
        _fail("undefined Pearson correlation from constant series")
    r = cross / math.sqrt(ss_left * ss_right)
    if not math.isfinite(r) or abs(r) >= 1:
        _fail("Pearson correlation is not finite/invertible")
    return r


def _analyze_row(root: pathlib.Path, row: dict[str, Any]) -> dict[str, Any]:
    binding, binding_hash = _read_json_pinned(
        root, row.get("binding", {}).get("path"), row.get("binding", {}).get("sha256"), "capture binding")
    capture, capture_hash = _read_json_pinned(
        root, row.get("sidecar", {}).get("path"), row.get("sidecar", {}).get("sha256"), "capture sidecar")
    e4_meta, e4_meta_hash = _read_json_pinned(
        root, row.get("metadata", {}).get("path"), row.get("metadata", {}).get("sha256"), "E4 metadata")
    e4 = capture.get("e4_series")
    holdout = capture.get("e4_holdout")
    row_id = row["capture_id"]

    if (binding.get("schema") != "sdr8266-e4-prospective-capture-binding-v1"
            or binding.get("capture_id") != row_id
            or binding.get("pair_id") != row.get("pair_id")
            or binding.get("profile") != row.get("profile")
            or binding.get("role") != row.get("role")
            or binding.get("block") != row.get("block")
            or binding.get("sequence") != row.get("sequence")
            or binding.get("active_first") != row.get("active_first")
            or binding.get("raw") != row.get("raw")
            or binding.get("metadata") != row.get("metadata")
            or binding.get("sidecar") != row.get("sidecar")
            or binding.get("plan_sha256") != PLAN_SHA256
            or binding.get("receiver_alias") != "Board A"
            or binding.get("source_alias") != "Board B"):
        _fail("capture binding does not match final manifest: " + row_id)
    if (capture.get("claim_class") != "PHYSICAL"
            or capture.get("result") != "PASS"
            or capture.get("device_alias") != "Board A"
            or holdout is None
            or holdout.get("capture_id") != row_id
            or holdout.get("pair_id") != row.get("pair_id")
            or holdout.get("profile") != row.get("profile")
            or holdout.get("role") != row.get("role")
            or holdout.get("block") != row.get("block")
            or holdout.get("sequence") != row.get("sequence")
            or holdout.get("active_first") != row.get("active_first")
            or capture.get("sample_decimation") != 16
            or capture.get("window_k") != 11
            or capture.get("requested_samples") != IQ_COUNT
            or capture.get("received_samples") != IQ_COUNT
            or capture.get("receiver_preparation", {}).get("readback_verified") is not True
            or capture.get("receiver_preparation", {}).get("gain_profile") != "sp8esa-rf0-vga0"
            or capture.get("receiver_preparation", {}).get("rf_gain_code") != 0
            or capture.get("receiver_preparation", {}).get("vga_gain_code") != 0
            or not isinstance(e4, dict)
            or e4.get("sample_count") != E4_COUNT
            or e4.get("sample_stride") != STRIDE
            or e4.get("raw_file") != pathlib.PurePosixPath(row["raw"]["path"]).name
            or e4.get("raw_sha256", "").lower() != row["raw"]["sha256"].lower()
            or e4.get("metadata_file") != pathlib.PurePosixPath(row["metadata"]["path"]).name
            or e4.get("metadata_sha256", "").lower() != row["metadata"]["sha256"].lower()):
        _fail("capture sidecar identity/configuration mismatch: " + row_id)

    e4_metadata = pathlib.PurePosixPath(row["metadata"]["path"]).name
    expected_mapping = {
        "format": "SDR8266-E4U32-v1",
        "endianness": "little",
        "register": "0x600005E4",
        "raw_file": pathlib.PurePosixPath(row["raw"]["path"]).name,
        "sample_count": E4_COUNT,
        "iq_sample_stride": STRIDE,
        "iq_sample_indices": "0, stride, 2*stride, ...",
        "paired_iq_file": capture.get("complex_file"),
        "sample_decimation": 16,
        "estimator_window_k": 11,
        "series_value_processing": "arithmetic mean of 16 raw E4 register reads",
    }
    for key, value in expected_mapping.items():
        if e4_meta.get(key) != value:
            _fail("E4 metadata " + key + " mismatch: " + row_id)
    if e4_meta.get("raw_sha256", "").lower() != row["raw"]["sha256"].lower():
        _fail("E4 metadata raw hash mismatch: " + row_id)

    if row.get("role") == "active":
        if (row.get("expected_frame_hex", "").lower() != holdout.get("expected_frame_hex", "").lower()
                or capture.get("transmission_control", {}).get("configuration", {}).get("frame_hex", "").lower()
                  != row.get("expected_frame_hex", "").lower()
                or capture.get("transmission_control", {}).get("start_verified") is not True
                or capture.get("transmission_control", {}).get("frame_complete_verified") is not True
                or capture.get("transmission_control", {}).get("stop_verified") is not True):
            _fail("active capture source binding mismatch: " + row_id)
    elif (row.get("expected_frame_hex") is not None
          or capture.get("transmitter_state_verified_off") is not True
          or capture.get("transmission_control") is not None):
        _fail("off capture does not preserve source-off control: " + row_id)

    e4_bytes, e4_hash = _read_pinned(root, row["raw"]["path"], row["raw"]["sha256"], "E4 raw stream")
    if len(e4_bytes) != E4_COUNT * 4:
        _fail("E4 byte/sample count mismatch: " + row_id)
    e4_values = [float(value[0]) for value in struct.iter_unpack("<I", e4_bytes)]
    if len(e4_values) != E4_COUNT:
        _fail("E4 decoded count mismatch: " + row_id)

    capture_directory = pathlib.PurePosixPath(row["sidecar"]["path"]).parent
    cf32_relative = str(capture_directory / capture["complex_file"])
    cf32_bytes, cf32_hash = _read_pinned(
        root, cf32_relative, capture.get("complex_sha256"), "CF32 raw stream")
    if len(cf32_bytes) != IQ_COUNT * 8:
        _fail("CF32 byte/sample count mismatch: " + row_id)
    cf32_metadata_relative = str(capture_directory / capture["metadata_file"])
    cf32_meta, cf32_meta_hash = _read_json_pinned(
        root, cf32_metadata_relative, capture.get("metadata_sha256"), "CF32 metadata")
    cf32_samples = list(struct.iter_unpack("<ff", cf32_bytes))
    if len(cf32_samples) != IQ_COUNT:
        _fail("CF32 decoded count mismatch: " + row_id)
    if (cf32_meta.get("format") != "complex-f32-le-interleaved-iq"
            or cf32_meta.get("sample_count") != IQ_COUNT
            or cf32_meta.get("iq_order") != "I,Q"
            or cf32_meta.get("device_alias") != "Board A"
            or cf32_meta.get("estimator_window_k") != 11
            or cf32_meta.get("sample_decimation") != 16
            or not _positive_finite(cf32_meta.get("sample_rate_hz"))
            or not _number_close(cf32_meta.get("sample_rate_hz"), e4_meta.get("iq_sample_rate_hz_observed"))):
        _fail("CF32 metadata or paired stream identity mismatch: " + row_id)

    log_e4 = [math.log1p(value) for value in e4_values]
    log_iq_power: list[float] = []
    for index in range(E4_COUNT):
        real, imag = cf32_samples[index * STRIDE]
        if not math.isfinite(real) or not math.isfinite(imag):
            _fail("non-finite CF32 value: " + row_id)
        power = real * real + imag * imag
        if not math.isfinite(power) or power < 0:
            _fail("invalid CF32 power: " + row_id)
        log_iq_power.append(math.log1p(power))
    r_value = _pearson(log_e4, log_iq_power)
    fisher = math.atanh(r_value)
    if not math.isfinite(fisher):
        _fail("undefined Fisher z: " + row_id)

    return {
        "capture_id": row_id,
        "pair_id": row.get("pair_id"),
        "pair_index_in_block": row.get("pair_index_in_block"),
        "profile": row.get("profile"),
        "block": row.get("block"),
        "sequence": row.get("sequence"),
        "role": row.get("role"),
        "active_first": row.get("active_first"),
        "expected_frame_hex": row.get("expected_frame_hex"),
        "mapping": "E4[n] ↔ CF32[4n]",
        "e4_sample_count": E4_COUNT,
        "cf32_sample_count": IQ_COUNT,
        "paired_sample_count": E4_COUNT,
        "pearson_r_log1p_e4_vs_log1p_cf32_power": r_value,
        "fisher_z": fisher,
        "inputs": {
            "binding": {"path": row["binding"]["path"], "sha256": binding_hash},
            "capture_sidecar": {"path": row["sidecar"]["path"], "sha256": capture_hash},
            "e4_raw": {"path": row["raw"]["path"], "sha256": e4_hash, "byte_count": len(e4_bytes)},
            "e4_metadata": {"path": row["metadata"]["path"], "sha256": e4_meta_hash},
            "cf32_raw": {"path": cf32_relative, "sha256": cf32_hash, "byte_count": len(cf32_bytes)},
            "cf32_metadata": {"path": cf32_metadata_relative, "sha256": cf32_meta_hash},
        },
    }


def _balanced_test(records: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(record["pair_id"], []).append(record)
    profile_pairs: dict[int, list[dict[str, Any]]] = {profile: [] for profile in PROFILES}
    pair_details: list[dict[str, Any]] = []
    for pair_id, members in grouped.items():
        if len(members) != 2:
            _fail("pair does not contain exactly two rows: " + pair_id)
        members.sort(key=lambda item: item["sequence"])
        first, second = members
        if (first["role"] == second["role"] or first["profile"] != second["profile"]
                or first["block"] != second["block"]
                or second["sequence"] != first["sequence"] + 1
                or first["active_first"] != second["active_first"]):
            _fail("invalid adjacent matched pair: " + pair_id)
        active = next(item for item in members if item["role"] == "active")
        off = next(item for item in members if item["role"] == "off")
        delta = active["fisher_z"] - off["fisher_z"]
        first_minus_second = first["fisher_z"] - second["fisher_z"]
        expected = first_minus_second if first["active_first"] else -first_minus_second
        if abs(delta - expected) > 1e-12:
            _fail("pair order and active/off Fisher-z difference disagree: " + pair_id)
        detail = {
            "pair_id": pair_id,
            "profile": first["profile"],
            "block": first["block"],
            "active_first": first["active_first"],
            "first_capture_id": first["capture_id"],
            "second_capture_id": second["capture_id"],
            "first_minus_second_fisher_z": first_minus_second,
            "active_minus_off_fisher_z": delta,
            "active_r": active["pearson_r_log1p_e4_vs_log1p_cf32_power"],
            "off_r": off["pearson_r_log1p_e4_vs_log1p_cf32_power"],
        }
        pair_details.append(detail)
        profile_pairs[first["profile"]].append(detail)
    if len(grouped) != EXPECTED_PAIRS:
        _fail("expected exactly 18 active/off pairs")
    for profile, items in profile_pairs.items():
        items.sort(key=lambda item: item["block"])
        if (len(items) != 6 or sum(item["active_first"] for item in items) != 3
                or len({item["block"] for item in items}) != 6):
            _fail("profile does not have six pairs with three active-first orders: profile " + str(profile))

    observed = math.fsum(item["active_minus_off_fisher_z"] for item in pair_details) / EXPECTED_PAIRS
    choices = tuple(tuple(itertools.combinations(range(6), 3)) for _ in PROFILES)
    extreme = 0
    ties = 0
    assignments = 0
    minimum = math.inf
    maximum = -math.inf
    for selected_profiles in itertools.product(*choices):
        total = 0.0
        for profile_index, profile in enumerate(PROFILES):
            selected = set(selected_profiles[profile_index])
            profile_items = profile_pairs[profile]
            for index, item in enumerate(profile_items):
                first_delta = item["first_minus_second_fisher_z"]
                total += first_delta if index in selected else -first_delta
        statistic = total / EXPECTED_PAIRS
        assignments += 1
        minimum = min(minimum, statistic)
        maximum = max(maximum, statistic)
        if statistic >= observed - RANDOMIZATION_TOLERANCE:
            extreme += 1
        if abs(statistic - observed) <= RANDOMIZATION_TOLERANCE:
            ties += 1
    if assignments != 8000:
        _fail("balanced within-profile order assignment count is not 8000")
    return {
        "statistic": observed,
        "one_sided_exact_upper_tail_rank": extreme,
        "assignment_count": assignments,
        "one_sided_exact_p": extreme / assignments,
        "tied_at_observed_within_tolerance": ties,
        "statistic_minimum": minimum,
        "statistic_maximum": maximum,
        "tie_tolerance": RANDOMIZATION_TOLERANCE,
        "pair_details": sorted(pair_details, key=lambda item: (item["profile"], item["block"])),
    }


def replay(root: pathlib.Path = REPO_ROOT) -> dict[str, Any]:
    root = root.resolve(strict=True)
    plan, manifest, plan_hash, manifest_hash, manifest_by_id = _validate_plan_and_manifest(root)
    records = [_analyze_row(root, manifest_by_id[row["capture_id"]]) for row in plan["schedule"]]
    active = [item for item in records if item["role"] == "active"]
    off = [item for item in records if item["role"] == "off"]
    if len(records) != EXPECTED_RECORDS or len(active) != 18 or len(off) != 18:
        _fail("expected all 36 captures: 18 active and 18 off")
    test = _balanced_test(records)
    profiles = []
    for profile in PROFILES:
        profile_active = [item for item in active if item["profile"] == profile]
        profile_off = [item for item in off if item["profile"] == profile]
        profile_pairs = [item for item in test["pair_details"] if item["profile"] == profile]
        profiles.append({
            "profile": profile,
            "active_records": len(profile_active),
            "off_records": len(profile_off),
            "active_median_r": statistics.median(
                item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in profile_active),
            "off_median_r": statistics.median(
                item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in profile_off),
            "mean_active_minus_off_fisher_z": (
                math.fsum(item["active_minus_off_fisher_z"] for item in profile_pairs) / 6),
        })
    geometry = manifest["session"]["geometry"]
    return {
        "schema": "sdr8266-e4-iq-aligned-energy-coupling-exploratory-v1",
        "claim_class": "EXPLORATORY_POSTHOC",
        "interpretation_boundary": (
            "The metric was selected after inspecting the Board A holdout. The assignment rank is exploratory, "
            "not confirmatory. This measures association between paired estimator outputs only; it does not "
            "identify register semantics, raw-ADC energy, calibrated RF power, coherent sampling, or an I/Q decoder."
        ),
        "physical_operations": "NOT_RUN_IN_THIS_ANALYSIS",
        "hardware_accessed": False,
        "radio_emission": False,
        "method": {
            "observable_pairing": "E4[n] ↔ CF32[4n], fixed by the hash-pinned E4 metadata; no lag, clock, timing, or feature search",
            "statistic_per_capture": "Pearson r(log1p(E4[n]), log1p(|CF32[4n]|^2)) over exactly 1024 paired values",
            "pair_statistic": "Fisher-z(active correlation) minus Fisher-z(matched-off correlation)",
            "randomization": "All 8000 allowed within-profile order assignments: choose 3 active-first pairs of 6 for each of 3 profiles",
            "randomization_side": "one-sided upper tail, ties counted within 1e-12",
            "samples": {"e4_per_capture": E4_COUNT, "cf32_per_capture": IQ_COUNT, "stride": STRIDE},
        },
        "inputs": {
            "final_manifest": {"path": MANIFEST_REL, "sha256": manifest_hash},
            "plan": {"path": PLAN_REL, "sha256": plan_hash},
            "schedule_sha256": manifest["schedule_sha256"],
            "capture_count": len(records),
            "matched_pair_count": EXPECTED_PAIRS,
            "profiles": list(PROFILES),
            "blocks": list(BLOCKS),
            "geometry": {
                "antenna_center_spacing_cm": geometry["antenna_center_spacing_cm"],
                "pcb_edge_gap_cm": geometry["pcb_edge_gap_cm"],
            },
        },
        "summary": {
            "active_records": len(active),
            "off_records": len(off),
            "active_median_r": statistics.median(
                item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in active),
            "active_r_minimum": min(item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in active),
            "active_r_maximum": max(item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in active),
            "off_median_r": statistics.median(
                item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in off),
            "off_r_minimum": min(item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in off),
            "off_r_maximum": max(item["pearson_r_log1p_e4_vs_log1p_cf32_power"] for item in off),
            "mean_active_minus_off_fisher_z": test["statistic"],
            "exact_balanced_order_test": {
                "assignments": test["assignment_count"],
                "upper_tail_rank": test["one_sided_exact_upper_tail_rank"],
                "one_sided_p": test["one_sided_exact_p"],
                "ties_at_observed": test["tied_at_observed_within_tolerance"],
                "statistic_minimum": test["statistic_minimum"],
                "statistic_maximum": test["statistic_maximum"],
            },
            "profiles": profiles,
        },
        "pairs": test["pair_details"],
        "records": records,
        "source_hashes": [
            _file_ref(root, NODE_REL, "analysis implementation"),
            _file_ref(root, ORACLE_REL, "independent standard-library oracle"),
        ],
    }


def _synthetic_test() -> dict[str, Any]:
    r = _pearson(
        [math.log1p(value) for value in (10, 20, 40, 50, 100)],
        [math.log1p(value) for value in (7, 15, 22, 55, 62)],
    )
    if not (0.9 < r < 1):
        _fail("synthetic aligned-energy Pearson self-test failed")
    records = []
    magnitude = 0.02
    for profile in PROFILES:
        for block in BLOCKS:
            active_first = block % 2 == 1
            d = magnitude if active_first else -magnitude
            first = {
                "pair_id": "synth-p" + str(profile) + "-b" + str(block),
                "profile": profile,
                "block": block,
                "sequence": 2 * (block - 1) + 1,
                "role": "active" if active_first else "off",
                "active_first": active_first,
                "fisher_z": d / 2,
                "pearson_r_log1p_e4_vs_log1p_cf32_power": 0.2,
                "capture_id": "synth-first-" + str(profile) + "-" + str(block),
            }
            second = dict(first)
            second.update({
                "sequence": first["sequence"] + 1,
                "role": "off" if active_first else "active",
                "fisher_z": -d / 2,
                "capture_id": "synth-second-" + str(profile) + "-" + str(block),
            })
            records.extend((first, second))
            magnitude += 0.01
    result = _balanced_test(records)
    if (result["assignment_count"] != 8000
            or result["one_sided_exact_upper_tail_rank"] != 1
            or result["tied_at_observed_within_tolerance"] != 1
            or result["one_sided_exact_p"] != 1 / 8000):
        _fail("synthetic balanced-order permutation self-test failed")
    return {
        "status": "PASS",
        "tests": 2,
        "correlation": r,
        "balanced_assignments": result["assignment_count"],
        "unique_maximum_rank": result["one_sided_exact_upper_tail_rank"],
        "exact_p": result["one_sided_exact_p"],
    }


def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    if args.self_test:
        print(json.dumps(_synthetic_test(), separators=(",", ":")))
        return 0
    result = replay()
    data = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if args.output is None:
        sys.stdout.buffer.write(data)
    else:
        destination = pathlib.Path(args.output)
        if not destination.is_absolute():
            destination = REPO_ROOT / destination
        resolved = destination.parent.resolve(strict=True) / destination.name
        try:
            resolved.relative_to(REPO_ROOT.resolve(strict=True))
        except ValueError:
            _fail("output must stay inside the repository")
        with resolved.open("xb") as stream:
            stream.write(data)
        print(json.dumps({"status": "PASS", "output": resolved.relative_to(REPO_ROOT).as_posix(),
                          "sha256": _sha(data)}, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
