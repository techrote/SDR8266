"""Independent standard-library verifier for RAW32 0.1.9 acqdiag receipts.

This checker intentionally does not import the primary RAW32 replay or
acquisition-diagnostic modules. It verifies the run's byte/hash/CRC chain,
independently decodes signed lower-20 A/B fields, reproduces descriptive
metrics and registered paired screens, and checks installation/restoration
receipts. It does not add RF or sample-clock interpretation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sdr8266-rawburst019-acqdiag-independent-verification/1"
EXPECTED_PLAN_SHA256 = "D4047CB72A4C2DC7FCAA304B9688AF8E661FBD500E8C92DFB4EAFC0E7E3FB7E2"
SAMPLES = 2048
FLOAT_TOLERANCE = 1e-15


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"non-finite JSON number is not accepted: {value}")


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"non-finite JSON number is not accepted: {value}")
    return parsed


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(
        path.read_text(encoding="utf-8"), parse_constant=_reject_nonfinite,
        parse_float=_finite_float)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _source_admission_passes(admission: dict[str, Any]) -> bool:
    estimated = admission.get("estimated_remaining_after_go_line_us")
    required = admission.get("required_remaining_after_go_line_us")
    return (
        admission.get("result") == "PASS" and
        isinstance(estimated, int) and not isinstance(estimated, bool) and
        isinstance(required, int) and not isinstance(required, bool) and
        required == 10_000 and estimated >= required
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _canonical_source_hash(path: Path) -> str:
    source = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(source.encode("utf-8")).hexdigest().upper()


def _repo_file(value: str | Path, *, label: str) -> Path:
    candidate = Path(value)
    resolved = (candidate if candidate.is_absolute() else ROOT / candidate).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the repository root: {value}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved


def _run_file(value: str, *, run_dir: Path, label: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"{label} must be a run-relative path without '..': {value}")
    resolved = (run_dir / candidate).resolve()
    try:
        resolved.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the run directory: {value}") from exc
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} is not a file: {resolved}")
    return resolved


def _claimed_file(value: str, *, label: str, expected_path: Path) -> Path:
    """Bind a receipt path string to an already confined expected repository file."""
    expected_path = _repo_file(expected_path, label=f"{label} expected file")
    windows = PureWindowsPath(value)
    if windows.is_absolute():
        expected_parts = expected_path.relative_to(ROOT.resolve()).parts
        claimed_parts = tuple(part.casefold() for part in windows.parts)
        expected_parts_folded = tuple(part.casefold() for part in expected_parts)
        if (not expected_parts_folded or
                claimed_parts[-len(expected_parts_folded):] != expected_parts_folded or
                "sdr8266" not in claimed_parts[:-len(expected_parts_folded)]):
            raise ValueError(f"{label} absolute path does not identify its expected repository file")
        return expected_path
    claimed = _repo_file(value, label=label)
    _require_equal(claimed, expected_path, f"{label} path")
    return claimed


def _require_equal(observed: Any, expected: Any, label: str) -> None:
    same_type = True
    if isinstance(expected, bool):
        same_type = isinstance(observed, bool)
    elif isinstance(expected, int):
        same_type = isinstance(observed, int) and not isinstance(observed, bool)
    elif isinstance(expected, float):
        same_type = (isinstance(observed, (int, float)) and
                     not isinstance(observed, bool) and
                     math.isfinite(float(observed)))
    if not same_type or observed != expected:
        raise ValueError(f"{label} differs: observed={observed!r}, expected={expected!r}")


def _require_finite_positive(value: Any, *, label: str, allow_zero: bool = False) -> float:
    if (not isinstance(value, (int, float)) or isinstance(value, bool) or
            not math.isfinite(float(value)) or
            (float(value) < 0.0 if allow_zero else float(value) <= 0.0)):
        raise ValueError(f"{label} must be a finite {'non-negative' if allow_zero else 'positive'} number")
    return float(value)


def _check_artifact(file_value: str, digest: str, *, label: str) -> Path:
    path = _repo_file(file_value, label=f"{label} file")
    if _sha256(path) != digest:
        raise ValueError(f"{label} SHA-256 does not match its frozen plan value")
    return path


def _verify_status_row(row: dict[str, Any], *, alias: str, port: str,
                       identity: str, label: str) -> None:
    _require_equal(row.get("port"), port, f"{label} {alias} port")
    _require_equal(row.get("usb_identity_sha256"), identity,
                   f"{label} {alias} USB identity")
    _require_equal(row.get("radio_off_verified"), True,
                   f"{label} {alias} radio-off readback")
    _require_equal(row.get("result"), "PASS", f"{label} {alias} result")


def _verify_tx_firmware(firmware: dict[str, Any], *, profile: dict[str, Any],
                        radio: str, label: str) -> None:
    for key, value in {
            "chip": "ESP8266EX", "firmware": profile["firmware"],
            "version": profile["version"], "cpu_mhz": profile["cpu_mhz"],
            "flash_bytes": 4_194_304, "apwr_code": profile["apwr_code"],
            "ask": profile["ask_code"], "radio": radio,
            "channel": 0, "center_mhz": 0, "tx_pll_offset_units": 0,
    }.items():
        _require_equal(firmware.get(key), value, f"{label} Board B firmware {key}")


def _verify_profile_row(row: dict[str, Any], *, profile: dict[str, Any],
                        label: str) -> None:
    firmware = row.get("firmware", {})
    for key, value in profile.items():
        if key == "host_baud":
            _require_equal(row.get("host_baud"), value, f"{label} host baud")
        else:
            _require_equal(firmware.get(key), value, f"{label} firmware {key}")


def _signed10(value: int) -> int:
    value &= 0x3FF
    return value - 1024 if value & 0x200 else value


def independent_metrics(payload: bytes, *, expected_samples: int = SAMPLES,
                        control_rms_floor: float = 0.001
                        ) -> dict[str, Any]:
    """Decode raw little-endian words and derive the stored code statistics."""
    if (not isinstance(expected_samples, int) or isinstance(expected_samples, bool) or
            expected_samples < 1):
        raise ValueError("expected sample count must be a positive integer")
    control_rms_floor = _require_finite_positive(
        control_rms_floor, label="control RMS floor", allow_zero=True)
    if len(payload) != expected_samples * 4:
        raise ValueError(
            f"RAW32 payload has {len(payload)} bytes; expected {expected_samples * 4}")
    pairs: list[tuple[int, int]] = []
    values: list[complex] = []
    for (word,) in struct.iter_unpack("<I", payload):
        a = _signed10(word & 0x3FF)
        b = _signed10((word >> 10) & 0x3FF)
        pairs.append((a, b))
        # CAP20 replay convention is I=A/512 and Q=-B/512.
        values.append(complex(a / 512.0, -b / 512.0))

    mean = sum(values, 0j) / expected_samples
    centered = [value - mean for value in values]
    rms = math.sqrt(sum(abs(value) ** 2 for value in centered) / expected_samples)
    lag = sum((left.conjugate() * right
               for left, right in zip(centered[:-1], centered[1:])), 0j)
    left_energy = sum(abs(value) ** 2 for value in centered[:-1])
    right_energy = sum(abs(value) ** 2 for value in centered[1:])
    denominator = math.sqrt(left_energy * right_energy)
    coherence = min(1.0, abs(lag) / denominator) if denominator > 0.0 else 0.0
    slope = math.atan2(lag.imag, lag.real) / (2.0 * math.pi) if abs(lag) > 0.0 else None
    unique_pairs = set(pairs)

    return {
        "sample_count": expected_samples,
        "unique_signed_ab_pair_count": len(unique_pairs),
        "all_samples_same_signed_ab_pair": len(unique_pairs) == 1,
        "constant_signed_ab_pair": list(next(iter(unique_pairs))) if len(unique_pairs) == 1 else None,
        "signed_a_code_min": min(pair[0] for pair in pairs),
        "signed_a_code_max": max(pair[0] for pair in pairs),
        "signed_b_code_min": min(pair[1] for pair in pairs),
        "signed_b_code_max": max(pair[1] for pair in pairs),
        "normalized_complex_mean": {
            "real": mean.real,
            "imag": mean.imag,
            "magnitude": abs(mean),
        },
        "mean_removed_rms_normalized_code_units": rms,
        "lag1_coherence": coherence,
        "phase_slope_cycles_per_sample": slope,
        "phase_slope_available": slope is not None,
        "low_ac_content_at_control_floor": rms <= control_rms_floor,
    }


def _compare_number(observed: Any, expected: Any, label: str) -> float:
    if expected is None:
        if observed is not None:
            raise ValueError(f"{label}: expected null phase slope, got {observed!r}")
        return 0.0
    for role, value in (("observed", observed), ("expected", expected)):
        if (not isinstance(value, (int, float)) or isinstance(value, bool) or
                not math.isfinite(float(value))):
            raise ValueError(f"{label}: {role} must be a finite number, got {value!r}")
    error = abs(float(observed) - float(expected))
    if error > FLOAT_TOLERANCE:
        raise ValueError(
            f"{label}: independent difference {error:.3g} exceeds {FLOAT_TOLERANCE:g}")
    return error


def _compare_metrics(observed: dict[str, Any], expected: dict[str, Any], *,
                     sequence: int) -> float:
    maximum = 0.0
    for key in (
            "sample_count", "unique_signed_ab_pair_count", "all_samples_same_signed_ab_pair",
            "constant_signed_ab_pair", "signed_a_code_min", "signed_a_code_max",
            "signed_b_code_min", "signed_b_code_max", "phase_slope_available",
            "low_ac_content_at_control_floor"):
        if observed.get(key) != expected.get(key):
            raise ValueError(
                f"capture {sequence} metric {key} differs: "
                f"primary={observed.get(key)!r}, independent={expected.get(key)!r}")
    for key in ("real", "imag", "magnitude"):
        maximum = max(maximum, _compare_number(
            observed.get("normalized_complex_mean", {}).get(key),
            expected["normalized_complex_mean"][key],
            f"capture {sequence} complex mean {key}"))
    for key in ("mean_removed_rms_normalized_code_units", "lag1_coherence",
                "phase_slope_cycles_per_sample"):
        maximum = max(maximum, _compare_number(
            observed.get(key), expected[key], f"capture {sequence} {key}"))
    return maximum


def verify(run_order_path: Path, analysis_path: Path, preregistration_path: Path,
           installation_path: Path, restoration_path: Path) -> dict[str, Any]:
    run_order_path = _repo_file(run_order_path, label="run order")
    analysis_path = _repo_file(analysis_path, label="analysis")
    preregistration_path = _repo_file(preregistration_path, label="preregistration")
    installation_path = _repo_file(installation_path, label="installation checkpoint")
    restoration_path = _repo_file(restoration_path, label="restoration checkpoint")
    plan = _json(preregistration_path)
    installation = _json(installation_path)
    order = _json(run_order_path)
    analysis = _json(analysis_path)
    restoration = _json(restoration_path)

    plan_hash = _sha256(preregistration_path)
    installation_hash = _sha256(installation_path)
    run_order_hash = _sha256(run_order_path)
    analysis_hash = _sha256(analysis_path)
    restoration_hash = _sha256(restoration_path)
    if plan_hash != EXPECTED_PLAN_SHA256:
        raise ValueError("preregistration differs from the reviewed, frozen attempt-03 plan")
    if (plan.get("schema") != "sdr8266-rawburst019-acqdiag-preregistration/1" or
            order.get("schema") != "sdr8266-rawburst019-acqdiag-run-order/1" or
            analysis.get("schema") != "sdr8266-rawburst019-acqdiag-analysis/2" or
            installation.get("schema") != "sdr8266-rawburst019-acqdiag-installation/1" or
            restoration.get("schema") != "sdr8266-rawburst019-acqdiag-restoration/1" or
            any(item.get("mission") != plan.get("mission")
                for item in (order, installation, restoration))):
        raise ValueError("receipt schemas or mission identity do not match attempt-03")
    expected_outputs = plan.get("outputs", {})
    _require_equal(run_order_path, _repo_file(
        preregistration_path.parent / expected_outputs["run_order"], label="planned run order"),
                   "run-order output path")
    _require_equal(analysis_path, _repo_file(
        preregistration_path.parent / expected_outputs["analysis"], label="planned analysis"),
                   "analysis output path")
    _require_equal(installation_path, _repo_file(
        preregistration_path.parent / expected_outputs["installation_checkpoint"],
        label="planned installation"),
        "installation output path")
    _require_equal(restoration_path, _repo_file(
        preregistration_path.parent / expected_outputs["restoration_checkpoint"],
        label="planned restoration"),
        "restoration output path")

    artifacts = plan.get("artifacts", {})
    _check_artifact(artifacts["raw32_map_receipt"]["file"],
                    artifacts["raw32_map_receipt"]["sha256"], label="RAW32 map receipt")
    for key in ("rawburst019_target", "restore_C"):
        item = artifacts[key]
        _check_artifact(item["image_file"], item["image_sha256"], label=f"{key} image")
        _check_artifact(item["receipt_file"], item["receipt_sha256"],
                        label=f"{key} build receipt")
    identity_plan = plan["identity_baseline_plan"]
    _check_artifact(identity_plan["file"], identity_plan["sha256"],
                    label="identity baseline plan")
    for alias, item in plan.get("preflight_receipts", {}).items():
        _check_artifact(item["file"], item["sha256"], label=f"Board {alias} preflight")

    ports = plan["device_scope"]["selected_ports"]
    identities = plan["usb_identity_sha256_by_alias"]
    if (set(ports) != set("ABC") or set(identities) != set("ABC") or
            plan["device_scope"].get("esp32_s3_operation") is not False or
            plan["device_scope"].get("pico_or_esp8285_operation") is not False):
        raise ValueError("attempt-03 device scope or A/B/C identity map is malformed")
    _require_equal(order.get("ports"), ports, "run-order port map")
    _require_equal(order.get("usb_identity_sha256_by_alias"), identities,
                   "run-order USB identity map")
    _require_equal(installation.get("ports"), ports, "installation port map")
    _require_equal(installation.get("usb_identity_sha256_by_alias"), identities,
                   "installation USB identity map")
    _require_equal(restoration.get("ports"), ports, "restoration port map")
    _require_equal(restoration.get("usb_identity_sha256_by_alias"), identities,
                   "restoration USB identity map")
    if (order.get("preregistration_sha256") != plan_hash or
            installation.get("preregistration_sha256") != plan_hash or
            restoration.get("preregistration_sha256") != plan_hash):
        raise ValueError("run/install/restore receipts do not bind the frozen plan hash")
    if (order.get("installation_checkpoint_sha256") != installation_hash or
            restoration.get("installation_checkpoint_sha256") != installation_hash or
            restoration.get("run_order_sha256") != run_order_hash or
            analysis.get("run_order_sha256") != run_order_hash):
        raise ValueError("run/install/restore receipt hashes do not form one bound chain")
    implementation_hashes = plan.get("implementation_file_sha256", {})
    if not implementation_hashes or order.get("implementation_file_sha256") != implementation_hashes:
        raise ValueError("plan and run-order source provenance maps differ")
    for relative, digest in implementation_hashes.items():
        source_path = _repo_file(relative, label=f"implementation source {relative}")
        if _canonical_source_hash(source_path) != digest:
            raise ValueError(f"implementation source hash differs from frozen plan: {relative}")

    receiver = plan["receiver_profile_during_run"]
    source_profile = plan["source_profile"]
    expected_receiver = {
        "board_alias": "C", "firmware": "sdr8266-rawburst", "version": "0.1.9",
        "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
        "channel": 1, "sample_count": SAMPLES, "capture_encoding": "raw32-le-u32",
        "prefill": "0x5AA", "source_pll_offset_units": 0,
        "receiver_pll_offset_units": [0, 12], "radio_off_after_each_capture": True,
    }
    expected_source = {
        "board_alias": "B", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "cpu_mhz": 80, "serial_baud": 115200, "channel": 1,
        "nominal_channel_center_mhz": 2412, "apwr_code": 32, "ask_code": 63,
        "tone_k": 0, "pulse_duration_ms": 30, "maximum_bounded_events": 4,
        "port_at_preflight": ports["B"], "usb_identity_sha256": identities["B"],
    }
    baseline_profiles = {
        "A": {"firmware": "sdr8266-rawburst", "version": "0.1.3", "cpu_mhz": 80,
              "flash_bytes": 4_194_304, "radio": "off", "rx_pll_offset_units": 0},
        "B": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18", "cpu_mhz": 80,
              "flash_bytes": 4_194_304, "radio": "off", "tx_pll_offset_units": 0,
              "apwr_code": 32, "ask": 63},
        "C": {"firmware": "sdr8266-rawburst", "version": "0.1.5", "cpu_mhz": 160,
              "flash_bytes": 4_194_304, "radio": "off", "rx_pll_offset_units": 0,
              "serial_baud": 460800, "serial_format": "8N1"},
    }
    target_profile = {
        "firmware": receiver["firmware"], "version": receiver["version"],
        "cpu_mhz": receiver["cpu_mhz"], "flash_bytes": 4_194_304,
        "radio": "off", "serial_baud": receiver["serial_baud"],
        "serial_format": receiver["serial_format"], "host_baud": receiver["serial_baud"],
        "rx_pll_offset_units": 0,
    }
    for key, value in expected_receiver.items():
        _require_equal(receiver.get(key), value, f"receiver profile {key}")
    for key, value in expected_source.items():
        _require_equal(source_profile.get(key), value, f"source profile {key}")
    fixed = plan.get("fixed_analysis", {})
    floor = _require_finite_positive(
        fixed.get("control_rms_floor_normalized"), label="control RMS floor", allow_zero=True)
    threshold = _require_finite_positive(
        fixed.get("minimum_active_to_off_rms_ratio"), label="active/off RMS threshold")
    consistency_threshold = _require_finite_positive(
        fixed.get("offset12_active_consistency_minimum_lag1_coherence"),
        label="+12 coherence threshold", allow_zero=True)

    _require_equal(_repo_file(order["preregistration_file"], label="run-order preregistration"),
                   preregistration_path, "run-order preregistration reference")
    _require_equal(_repo_file(order["installation_checkpoint_file"],
                              label="run-order installation checkpoint"),
                   installation_path, "run-order installation reference")
    _require_equal(_repo_file(restoration["preregistration_file"],
                              label="restoration preregistration"),
                   preregistration_path, "restoration preregistration reference")
    _require_equal(_repo_file(restoration["installation_checkpoint_file"],
                              label="restoration installation checkpoint"),
                   installation_path, "restoration installation reference")
    _require_equal(_repo_file(restoration["run_order_file"], label="restoration run order"),
                   run_order_path, "restoration run-order reference")
    target_image_sha = artifacts["rawburst019_target"]["image_sha256"]
    _require_equal(order.get("target_image_sha256"), target_image_sha,
                   "run-order target image hash")
    for alias in "ABC":
        _verify_status_row(order.get("final_status", {}).get(alias, {}), alias=alias,
                           port=ports[alias], identity=identities[alias],
                           label="run final safe-off")
        _verify_profile_row(order["final_status"][alias],
                            profile=target_profile if alias == "C" else baseline_profiles[alias],
                            label=f"run final Board {alias}")

    if (plan.get("result") != "NOT-RUN" or
            order.get("result") != "PASS" or order.get("failure") is not None or
            order.get("completed_sequence_count") != 8 or
            order.get("all_devices_radio_off_verified") is not True or
            order.get("preregistration_sha256") != plan_hash or
            order.get("installation_checkpoint_sha256") != installation_hash or
            analysis.get("analysis_result") != "PASS" or
            analysis.get("run_order_sha256") != run_order_hash):
        raise ValueError("plan, install, run order, analysis, or final-off gate does not pass")

    planned_schedule = plan.get("schedule")
    if order.get("expected_schedule") != planned_schedule:
        raise ValueError("run-order expected schedule differs from the preregistered plan")
    if (not isinstance(planned_schedule, list) or len(planned_schedule) != 8 or
            [row.get("sequence") for row in planned_schedule] != list(range(1, 9))):
        raise ValueError("frozen plan schedule is not the exact eight-row experiment")
    plan_pairs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for schedule_row in planned_schedule:
        plan_pairs[schedule_row["pair_id"]].append(schedule_row)
    if len(plan_pairs) != 4:
        raise ValueError("frozen plan must contain exactly four adjacent pairs")
    for pair_id, members in plan_pairs.items():
        if (len(members) != 2 or members[1]["sequence"] != members[0]["sequence"] + 1 or
                {member["source_mode"] for member in members} != {"bounded-active", "source-off"} or
                members[0]["receiver_pll_offset_units"] != members[1]["receiver_pll_offset_units"] or
                members[0]["block"] != members[1]["block"] or
                members[0]["pair_order"] != members[1]["pair_order"]):
            raise ValueError(f"frozen pair {pair_id} is not adjacent and balanced")
        expected_order = ("on-first" if members[0]["source_mode"] == "bounded-active"
                          else "off-first")
        if any(member["pair_order"] != expected_order for member in members):
            raise ValueError(f"frozen pair {pair_id} order label is inconsistent")
    if ({row["receiver_pll_offset_units"] for row in planned_schedule} != {0, 12} or
            sum(row["source_mode"] == "bounded-active" for row in planned_schedule) !=
            plan["randomization"]["bounded_active_events"]):
        raise ValueError("frozen schedule offsets or active-event maximum differ from the plan")
    if (installation.get("result") != "PASS" or
            installation.get("installed_profiles_verified") is not True or
            installation.get("all_devices_radio_off_verified") is not True or
            installation.get("preregistration_sha256") != plan_hash or
            installation.get("target_image_sha256") !=
            plan.get("artifacts", {}).get("rawburst019_target", {}).get("image_sha256")):
        raise ValueError("installation does not bind the exact plan and target image")
    install_steps = installation.get("steps", [])
    target_sha = plan["artifacts"]["rawburst019_target"]["image_sha256"]
    target_artifact = plan["artifacts"]["rawburst019_target"]
    if (len(install_steps) != 1 or install_steps[0].get("board_alias") != "C" or
            install_steps[0].get("port") != ports["C"] or
            install_steps[0].get("usb_identity_sha256") != identities["C"] or
            install_steps[0].get("flash", {}).get("write_verify") != "PASS" or
            install_steps[0].get("flash", {}).get("image_sha256") != target_sha or
            install_steps[0].get("flash", {}).get("readback_sha256") != target_sha or
            install_steps[0].get("flash", {}).get("readback_sha256_check") != "PASS" or
            install_steps[0].get("flash", {}).get("readback_bytes") !=
            target_artifact.get("image_bytes")):
        raise ValueError("installation did not flash and read back the exact Board C target")
    _claimed_file(install_steps[0]["flash"]["image_file"],
                  label="installed Board C image", expected_path=_repo_file(
                      target_artifact["image_file"], label="planned Board C image"))
    if (installation.get("installation_order") != ["C"] or
            installation.get("final_safe_off_status") is None or
            installation.get("pre_install_status") is None):
        raise ValueError("installation does not record the expected C-only operation and A/B/C status")
    for alias in "ABC":
        _verify_status_row(installation["pre_install_status"][alias], alias=alias,
                           port=ports[alias], identity=identities[alias],
                           label="pre-install")
        _verify_profile_row(installation["pre_install_status"][alias],
                            profile=baseline_profiles[alias],
                            label=f"pre-install Board {alias}")
        if alias == "A":
            _require_equal(installation["pre_install_status"][alias].get("host_baud"),
                           115200, "pre-install Board A host baud")
        elif alias == "C":
            _require_equal(installation["pre_install_status"][alias].get("host_baud"),
                           460800, "pre-install Board C host baud")
        _verify_status_row(installation["final_safe_off_status"][alias], alias=alias,
                           port=ports[alias], identity=identities[alias],
                           label="post-install safe-off")
        _verify_profile_row(installation["final_safe_off_status"][alias],
                            profile=target_profile if alias == "C" else baseline_profiles[alias],
                            label=f"post-install Board {alias}")
    install_status = install_steps[0].get("post_install_status", {})
    install_firmware = install_status.get("firmware", {})
    for key, value in {
            "firmware": receiver["firmware"], "version": receiver["version"],
            "cpu_mhz": receiver["cpu_mhz"], "serial_baud": receiver["serial_baud"],
            "serial_format": receiver["serial_format"], "raw32_encoding": receiver["capture_encoding"],
            "raw32_prepare_go": True, "raw32_ready_lease_ms": receiver["ready_lease_ms"],
            "flash_bytes": 4_194_304,
    }.items():
        _require_equal(install_firmware.get(key), value, f"installed Board C firmware {key}")
    _verify_status_row(install_status, alias="C", port=ports["C"],
                       identity=identities["C"], label="installed")

    if (restoration.get("result") != "PASS" or
            restoration.get("restored_profile_verified") is not True or
            restoration.get("all_devices_radio_off_verified") is not True or
            restoration.get("preregistration_sha256") != plan_hash or
            restoration.get("installation_checkpoint_sha256") != installation_hash or
            restoration.get("run_order_sha256") != run_order_hash):
        raise ValueError("restoration does not bind the run and verify all boards off")
    restore_steps = restoration.get("steps", [])
    if len(restore_steps) != 1:
        raise ValueError("restoration should contain exactly one Board C app-image write")
    restore_plan = plan.get("artifacts", {}).get("restore_C", {})
    c_restore = next((row for row in restore_steps if row.get("board_alias") == "C"), None)
    if (c_restore is None or c_restore.get("result") != "PASS" or
            c_restore.get("port") != ports["C"] or
            c_restore.get("usb_identity_sha256") != identities["C"] or
            c_restore.get("image_sha256") != restore_plan.get("image_sha256") or
            c_restore.get("flash", {}).get("readback_sha256") != restore_plan.get("image_sha256") or
            c_restore.get("flash", {}).get("readback_sha256_check") != "PASS"):
        raise ValueError("Board C exact app-image restoration readback did not pass")
    if c_restore.get("flash", {}).get("readback_bytes") != restore_plan.get("image_bytes"):
        raise ValueError("Board C restoration did not read back the exact planned image length")
    _claimed_file(c_restore["image_file"], label="restoration image",
                  expected_path=_repo_file(restore_plan["image_file"],
                                           label="planned restoration image"))
    _claimed_file(c_restore["flash"]["image_file"], label="restoration flash image",
                  expected_path=_repo_file(restore_plan["image_file"],
                                           label="planned restoration flash image"))
    safe_off = restoration.get("final_safe_off_status", {})
    if set(safe_off) != set("ABC") or any(
            row.get("result") != "PASS" or row.get("radio_off_verified") is not True
            for row in safe_off.values()):
        raise ValueError("restoration final safe-off status does not pass for A/B/C")
    if restoration.get("restoration_order") != ["C"]:
        raise ValueError("restoration order did not target Board C only")
    for alias in "ABC":
        _verify_status_row(safe_off[alias], alias=alias, port=ports[alias],
                           identity=identities[alias], label="restoration safe-off")
        _verify_profile_row(safe_off[alias], profile=baseline_profiles[alias],
                            label=f"restoration Board {alias}")
        if alias == "A":
            _require_equal(safe_off[alias].get("host_baud"), 115200,
                           "restored Board A host baud")
        elif alias == "C":
            _require_equal(safe_off[alias].get("host_baud"), 460800,
                           "restored Board C host baud")
    restored_status = c_restore.get("post_restore_status", {})
    restored_firmware = restored_status.get("firmware", {})
    for key, value in {
            "firmware": "sdr8266-rawburst", "version": "0.1.5",
            "cpu_mhz": 160, "serial_baud": 460800, "serial_format": "8N1",
            "radio": "off", "rx_pll_offset_units": 0,
    }.items():
        _require_equal(restored_firmware.get(key), value, f"restored Board C firmware {key}")
    _verify_status_row(restored_status, alias="C", port=ports["C"],
                       identity=identities["C"], label="restored")

    expected_captures = analysis.get("captures")
    planned_rows = planned_schedule
    actual_rows = order.get("captures")
    if (not isinstance(actual_rows, list) or len(actual_rows) != 8 or
            not isinstance(expected_captures, list) or len(expected_captures) != 8):
        raise ValueError("independent replay requires all eight run-order and analysis rows")
    expected_sequences = set(range(1, 9))
    if ({row.get("sequence") for row in actual_rows} != expected_sequences or
            {row.get("sequence") for row in expected_captures} != expected_sequences):
        raise ValueError("run order or analysis has duplicate, missing, or unexpected sequence numbers")
    analysis_by_seq = {row.get("sequence"): row for row in expected_captures}
    schedule_by_seq = {row.get("sequence"): row for row in planned_rows}
    run_dir = run_order_path.parent
    analyzed_rows: list[dict[str, Any]] = []
    pair_members: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in sorted(actual_rows, key=lambda item: item.get("sequence", -1)):
        sequence = row.get("sequence")
        if sequence not in analysis_by_seq or sequence not in schedule_by_seq:
            raise ValueError(f"capture sequence {sequence!r} is not in plan and analysis")
        schedule = schedule_by_seq[sequence]
        analyzed = analysis_by_seq[sequence]
        expected_row = {
            "sequence": schedule["sequence"], "block": schedule["block"],
            "pair_id": schedule["pair_id"], "pair_order": schedule["pair_order"],
            "receiver_alias": schedule["receiver_alias"],
            "receiver_port": ports[receiver["board_alias"]],
            "receiver_usb_identity_sha256": identities[receiver["board_alias"]],
            "source_alias": source_profile["board_alias"],
            "source_port": source_profile["port_at_preflight"],
            "source_usb_identity_sha256": source_profile["usb_identity_sha256"],
            "receiver_pll_offset_units_requested": schedule["receiver_pll_offset_units"],
            "source_pll_offset_units_requested": receiver["source_pll_offset_units"],
            "source_mode": schedule["source_mode"], "prefill": schedule["prefill"],
            "receiver_pll_offset_units": schedule["receiver_pll_offset_units"],
        }
        if row.get("result") != "PASS":
            raise ValueError(f"capture sequence {sequence} did not pass the run gate")
        for key, value in expected_row.items():
            _require_equal(row.get(key), value, f"capture {sequence} planned {key}")
        if (row.get("capture_result", {}).get("result") != "PASS" or
                analyzed.get("pair_id") != row.get("pair_id") or
                analyzed.get("source_mode") != row.get("source_mode") or
                analyzed.get("receiver_alias") != row.get("receiver_alias") or
                analyzed.get("receiver_pll_offset_units_requested") !=
                row.get("receiver_pll_offset_units_requested") or
                analyzed.get("source_pll_offset_units_requested") !=
                row.get("source_pll_offset_units_requested") or
                analyzed.get("sequence") != sequence):
            raise ValueError(f"capture sequence {sequence} differs from the frozen run plan")
        receipt_profile = row.get("receipt_profile", {})
        for key, value in {
                "channel": receiver["channel"], "firmware_version": receiver["version"],
                "prefill": schedule["prefill"].removeprefix("0x"),
                "sample_count": receiver["sample_count"],
                "source_off_control": schedule["source_mode"] == "source-off",
        }.items():
            _require_equal(receipt_profile.get(key), value,
                           f"capture {sequence} receipt profile {key}")
        for phase in ("before", "after"):
            _verify_status_row(row[f"receiver_status_{phase}"], alias="C",
                               port=ports["C"], identity=identities["C"],
                               label=f"capture {sequence} receiver {phase}")
            _verify_profile_row(row[f"receiver_status_{phase}"], profile=target_profile,
                                label=f"capture {sequence} receiver {phase}")
            source_status = row[f"source_status_{phase}"]
            _verify_status_row(source_status, alias="B", port=ports["B"],
                               identity=identities["B"],
                               label=f"capture {sequence} source {phase}")
            _verify_tx_firmware(source_status.get("firmware", {}),
                                profile=source_profile, radio="off",
                                label=f"capture {sequence} source {phase}")
        payload_path = _run_file(row["payload_file"], run_dir=run_dir,
                                 label=f"capture {sequence} payload")
        sidecar_path = _run_file(row["capture_receipt_file"], run_dir=run_dir,
                                  label=f"capture {sequence} sidecar")
        if sidecar_path != payload_path.with_name(payload_path.name + ".capture.json"):
            raise ValueError(f"capture {sequence} sidecar is not adjacent to its payload")
        payload = payload_path.read_bytes()
        sidecar = _json(sidecar_path)
        device_sequence = sidecar.get("capture_sequence")
        if not isinstance(device_sequence, int) or isinstance(device_sequence, bool) or device_sequence < 1:
            raise ValueError(f"capture {sequence} has no valid receiver-local sequence")
        payload_sha = _sha256(payload_path)
        sidecar_sha = _sha256(sidecar_path)
        crc = f"{zlib.crc32(payload) & 0xFFFFFFFF:08X}"
        if (payload_sha != row.get("payload_sha256") or
                payload_sha != sidecar.get("payload_sha256") or
                sidecar_sha != row.get("capture_receipt_sha256") or
                len(payload) != SAMPLES * 4 or
                sidecar.get("payload_bytes") != len(payload) or
                sidecar.get("sample_count") != SAMPLES or
                sidecar.get("payload_crc32_expected") != crc or
                sidecar.get("payload_crc32_actual") != crc or
                sidecar.get("result") != "PASS" or
                sidecar.get("capture_sequence") != device_sequence):
            raise ValueError(f"capture {sequence} independent byte/hash/CRC validation failed")

        capture_result = row["capture_result"]
        _claimed_file(sidecar["payload_file"], label=f"capture {sequence} sidecar payload",
                      expected_path=payload_path)
        _claimed_file(sidecar["receipt_file"], label=f"capture {sequence} sidecar receipt",
                      expected_path=sidecar_path)
        _claimed_file(capture_result["payload_file"],
                      label=f"capture {sequence} run-order payload",
                      expected_path=payload_path)
        _require_equal(capture_result.get("payload_sha256"), payload_sha,
                       f"capture {sequence} nested payload hash")
        _require_equal(capture_result.get("capture_port"), ports[receiver["board_alias"]],
                       f"capture {sequence} nested capture port")
        _require_equal(capture_result.get("capture_port_usb_identity_sha256"),
                       identities[receiver["board_alias"]],
                       f"capture {sequence} nested capture identity")
        _require_equal(capture_result.get("channel"), receiver["channel"],
                       f"capture {sequence} nested capture channel")
        _require_equal(capture_result.get("capture_sequence"), device_sequence,
                       f"capture {sequence} receiver-local sequence")

        sidecar_device = sidecar.get("device", {})
        for key, value in {
                "firmware": receiver["firmware"], "version": receiver["version"],
                "cpu_mhz": receiver["cpu_mhz"], "flash_bytes": 4_194_304,
                "chip": "ESP8266EX", "raw32_encoding": receiver["capture_encoding"],
                "raw32_capable": True, "raw32_prepare_go": True,
                "raw32_ready_lease_ms": receiver["ready_lease_ms"],
        }.items():
            _require_equal(sidecar_device.get(key), value,
                           f"capture {sequence} receiver device profile {key}")
        for key, value in {
                "capture_port": ports[receiver["board_alias"]],
                "capture_port_usb_identity_sha256": identities[receiver["board_alias"]],
                "source_port_usb_identity_sha256": identities[source_profile["board_alias"]],
                "serial_baud": receiver["serial_baud"],
                "serial_format": receiver["serial_format"],
                "channel": receiver["channel"],
                "sample_count": receiver["sample_count"],
                "received_sample_count": receiver["sample_count"],
                "receiver_pll_offset_units_requested": schedule["receiver_pll_offset_units"],
                "source_pll_offset_units_requested": receiver["source_pll_offset_units"],
                "encoding": receiver["capture_encoding"],
                "complex_convention": "I=A/512, Q=-B/512",
                "source_off_control": schedule["source_mode"] == "source-off",
                "source_rf_stimulus_commanded_by_capture_host": schedule["source_mode"] == "bounded-active",
                "mission": plan["mission"],
        }.items():
            _require_equal(sidecar.get(key), value, f"capture {sequence} sidecar {key}")
        _require_equal(sidecar.get("radio_state_after_capture"), "off",
                       f"capture {sequence} receiver final radio state")
        _compare_number(sidecar.get("sample_rate_hz_user_supplied"),
                        receiver["sample_rate_hz_user_supplied"],
                        f"capture {sequence} nominal sample-rate field")
        _require_equal(sidecar.get("sample_rate_is_physical_measurement"), False,
                       f"capture {sequence} sample-rate calibration status")
        _require_equal(sidecar.get("source_pll_offset_hz_requested"), 0.0,
                       f"capture {sequence} source nominal offset")
        ready_go = sidecar.get("raw32_prepare_go", {})
        ready = ready_go.get("ready", {})
        _require_equal(ready_go.get("go_attempted"), True,
                       f"capture {sequence} one-shot GO attempt")
        _require_equal(ready.get("result"), "READY", f"capture {sequence} READY status")
        _require_equal(ready.get("sequence"), device_sequence,
                       f"capture {sequence} receiver READY sequence")
        _require_equal(ready.get("sample_count"), receiver["sample_count"],
                       f"capture {sequence} READY sample count")
        _require_equal(ready.get("prefill"), schedule["prefill"].removeprefix("0x"),
                       f"capture {sequence} READY prefill")
        end_fields = ready_go.get("end_wire_fields", {})
        if (end_fields.get("seq") != str(device_sequence) or
                end_fields.get("changed") != str(receiver["sample_count"]) or
                end_fields.get("guard") != "0" or end_fields.get("outside") != "0" or
                end_fields.get("radio_off") != "1"):
            raise ValueError(f"capture {sequence} end trailer does not bind sequence/count/safe-off")

        for key, value in {
                "sequence": sequence, "pair_id": schedule["pair_id"],
                "receiver_alias": schedule["receiver_alias"],
                "receiver_pll_offset_units_requested": schedule["receiver_pll_offset_units"],
                "source_mode": schedule["source_mode"],
                "payload_file": payload_path.name,
                "payload_sha256": payload_sha,
                "capture_receipt_file": sidecar_path.name,
                "capture_receipt_sha256": sidecar_sha,
        }.items():
            _require_equal(analyzed.get(key), value,
                           f"capture {sequence} primary analysis binding {key}")

        source_off = row.get("source_mode") == "source-off"
        if sidecar.get("source_off_control") is not source_off:
            raise ValueError(f"capture {sequence} source mode differs from its sidecar")
        gates = sidecar.get("capture_integrity_gates", {})
        required_integrity = (
            "firmware_success_path", "crc32_match", "exact_sample_count",
            "outside_buffer_zero", "guard_zero",
            "target_unwritten_and_overrun_error_gates_passed", "radio_off")
        if any(gates.get(key) is not True for key in required_integrity):
            raise ValueError(f"capture {sequence} lacks an acquisition integrity PASS")
        if source_off:
            off = sidecar.get("source_off_status", {})
            if (sidecar.get("source_state_gate", {}).get("result") != "PASS" or
                    off.get("radio_off_verified") is not True or
                    off.get("before_receiver_init", {}).get("radio") != "off" or
                    off.get("after_receiver_prepare", {}).get("radio") != "off" or
                    off.get("after_capture", {}).get("radio_off_verified") is not True):
                raise ValueError(f"capture {sequence} lacks source-off status validation")
            for label, status in (
                    ("before receiver init", off.get("before_receiver_init", {})),
                    ("after receiver prepare", off.get("after_receiver_prepare", {})),
                    ("after capture", off.get("after_capture", {}).get("firmware", {}))):
                _verify_tx_firmware(status, profile=source_profile, radio="off",
                                    label=f"capture {sequence} source-off {label}")
        else:
            source = sidecar.get("source_control", {})
            start = source.get("start", {})
            gate = source.get("capture_gate_check", {})
            admission = source.get("capture_gate_go_admission", {})
            finish = source.get("finish", {})
            duration = source_profile["pulse_duration_ms"]
            if (gate.get("pulse_duration_ms") != duration or
                    gate.get("tx_active_readback") is not True or
                    gate.get("tone_gate_register_readback") is not True or
                    not _source_admission_passes(admission) or
                    finish.get("shutdown_checks_passed") is not True or
                    "TX_STOPPED" not in finish.get("stop_ack", "") or
                    finish.get("final_firmware", {}).get("radio") != "off"):
                raise ValueError(f"capture {sequence} bounded source start/gate/stop checks failed")
            initial_tx = start.get("initial_firmware", {})
            final_tx = finish.get("final_firmware", {})
            _verify_tx_firmware(initial_tx, profile=source_profile, radio="off",
                                label=f"capture {sequence} source pre-start")
            _verify_tx_firmware(final_tx, profile=source_profile, radio="off",
                                label=f"capture {sequence} source final")
            _require_equal(start.get("source_pll_offset_units_requested"),
                           receiver["source_pll_offset_units"],
                           f"capture {sequence} source requested PLL units")
            _require_equal(gate.get("pulse_duration_ms"), duration,
                           f"capture {sequence} source pulse duration")
            if ("pulse_ms=30" not in start.get("start_ack", "") or
                    "channel=1" not in start.get("start_ack", "") or
                    "tone_k=0" not in start.get("start_ack", "") or
                    "center_mhz=2412" not in start.get("start_ack", "") or
                    "ask=63" not in start.get("start_ack", "") or
                    "apwr_code=32" not in start.get("start_ack", "")):
                raise ValueError(f"capture {sequence} lacks a 30 ms TX start acknowledgement")

        metrics = independent_metrics(
            payload, expected_samples=receiver["sample_count"],
            control_rms_floor=floor)
        max_error = _compare_metrics(analyzed.get("metrics", {}), metrics,
                                     sequence=sequence)
        replayed = {
            "sequence": sequence,
            "pair_id": row["pair_id"],
            "receiver_pll_offset_units_requested": row[
                "receiver_pll_offset_units_requested"],
            "source_mode": row["source_mode"],
            "payload_file": Path(row["payload_file"]).as_posix(),
            "payload_bytes": len(payload),
            "payload_sha256": payload_sha,
            "capture_receipt_file": Path(row["capture_receipt_file"]).as_posix(),
            "capture_receipt_sha256": sidecar_sha,
            "payload_crc32_iso_hdlc": crc,
            "strict_source_receipt_integrity": "PASS",
            "independent_metrics": metrics,
            "primary_analysis_max_abs_float_difference": max_error,
        }
        analyzed_rows.append(replayed)
        pair_members[row["pair_id"]].append(replayed)

    fixed = plan.get("fixed_analysis", {})
    pair_results: list[dict[str, Any]] = []
    for pair_id, members in sorted(pair_members.items()):
        if (len(members) != 2 or
                sorted(item["source_mode"] for item in members) !=
                ["bounded-active", "source-off"]):
            raise ValueError(f"pair {pair_id} must contain exactly one active and one source-off row")
        active = next(item for item in members if item["source_mode"] == "bounded-active")
        off = next(item for item in members if item["source_mode"] == "source-off")
        if (active["receiver_pll_offset_units_requested"] !=
                off["receiver_pll_offset_units_requested"]):
            raise ValueError(f"pair {pair_id} mixes requested receiver offsets")
        active_rms = active["independent_metrics"]["mean_removed_rms_normalized_code_units"]
        off_rms = off["independent_metrics"]["mean_removed_rms_normalized_code_units"]
        ratio = active_rms / off_rms if off_rms > floor else None
        disposition = "INCONCLUSIVE" if ratio is None else (
            "PASS" if ratio >= threshold else "FAIL")
        screen_key = "offset_0" if active["receiver_pll_offset_units_requested"] == 0 else "offset_plus_12"
        offset_result = analysis["gates"]["commanded_source_state_ac_rms_screen"].get(screen_key, {})
        primary_matches = [pair for pair in offset_result.get("pairs", [])
                           if pair.get("pair_id") == pair_id]
        if len(primary_matches) != 1:
            raise ValueError(f"analysis must contain exactly one screen row for pair {pair_id}")
        primary = primary_matches[0]
        ratio_error = _compare_number(primary.get("active_to_off_rms_ratio"), ratio,
                                      f"pair {pair_id} active/off ratio")
        _compare_number(primary.get("active_mean_removed_rms_normalized_code_units"),
                        active_rms, f"pair {pair_id} active RMS")
        _compare_number(primary.get("source_off_mean_removed_rms_normalized_code_units"),
                        off_rms, f"pair {pair_id} source-off RMS")
        _require_equal(primary.get("minimum_ratio"), threshold, f"pair {pair_id} threshold")
        _require_equal(primary.get("control_rms_floor_normalized_code_units"), floor,
                       f"pair {pair_id} control floor")
        _require_equal(primary.get("receiver_pll_offset_units_requested"),
                       active["receiver_pll_offset_units_requested"],
                       f"pair {pair_id} offset")
        _require_equal(primary.get("result"), disposition,
                       f"pair {pair_id} registered screen disposition")
        pair_results.append({
            "pair_id": pair_id,
            "receiver_pll_offset_units_requested": active[
                "receiver_pll_offset_units_requested"],
            "active_rms_normalized_code_units": active_rms,
            "source_off_rms_normalized_code_units": off_rms,
            "active_to_off_rms_ratio": ratio,
            "minimum_ratio": threshold,
            "control_rms_floor": floor,
            "result": disposition,
            "primary_ratio_abs_difference": ratio_error,
        })
    if len(pair_results) != 4:
        raise ValueError("independent replay did not find exactly four matched pairs")

    offset_screens: dict[str, Any] = {}
    for offset, label in ((0, "offset_0"), (12, "offset_plus_12")):
        rows = [pair for pair in pair_results
                if pair["receiver_pll_offset_units_requested"] == offset]
        if len(rows) != 2:
            raise ValueError(f"requested offset {offset} does not have two independent pairs")
        disposition = "INCONCLUSIVE" if any(row["result"] == "INCONCLUSIVE" for row in rows) else (
            "PASS" if all(row["result"] == "PASS" for row in rows) else "FAIL")
        primary = analysis["gates"]["commanded_source_state_ac_rms_screen"][label]
        _require_equal(primary.get("result"), disposition,
                       f"requested offset {offset} summary result")
        _require_equal(primary.get("receiver_pll_offset_units_requested"), offset,
                       f"requested offset {offset} summary offset")
        _require_equal(primary.get("matched_pair_count"), len(rows),
                       f"requested offset {offset} matched-pair count")
        _require_equal(primary.get("required_pair_ratio_results"),
                       [row["result"] for row in sorted(rows, key=lambda item: item["pair_id"])],
                       f"requested offset {offset} pair dispositions")
        primary_pairs = sorted(pair["pair_id"] for pair in primary.get("pairs", []))
        _require_equal(primary_pairs, sorted(row["pair_id"] for row in rows),
                       f"requested offset {offset} pair IDs")
        offset_screens[label] = {
            "matched_pair_count": len(rows), "result": disposition,
            "pairs": [row["pair_id"] for row in rows],
            "scope": "independent code-domain arithmetic; not RF detection or calibrated amplitude",
        }

    centered_active = [row for row in analyzed_rows
                       if row["receiver_pll_offset_units_requested"] == 0 and
                       row["source_mode"] == "bounded-active"]
    centered_low_count = sum(
        row["independent_metrics"]["low_ac_content_at_control_floor"]
        for row in centered_active)
    centered_result = (
        "BOTH_CENTERED_ACTIVE_RECORDS_LOW_AC" if centered_low_count == len(centered_active)
        else "MIXED_CENTERED_ACTIVE_CONTENT" if centered_low_count
        else "CENTERED_ACTIVE_RECORDS_ABOVE_AC_FLOOR")
    centered_summary = analysis.get("centered_active_content_summary", {})
    _require_equal(centered_summary.get("active_record_count"), len(centered_active),
                   "centered active-record count")
    _require_equal(centered_summary.get("low_ac_record_count"), centered_low_count,
                   "centered low-AC record count")
    _require_equal(centered_summary.get("result"), centered_result,
                   "centered active-content summary")

    offset12_active = [row for row in analyzed_rows
                       if row["receiver_pll_offset_units_requested"] == 12 and
                       row["source_mode"] == "bounded-active"]
    if len(offset12_active) != 2:
        raise ValueError("+12 exploratory consistency screen requires two active records")
    offset12_metrics = [row["independent_metrics"] for row in offset12_active]
    offset12_rms_ok = all(
        row["mean_removed_rms_normalized_code_units"] > floor
        for row in offset12_metrics)
    offset12_coherence = min(row["lag1_coherence"] for row in offset12_metrics)
    slopes = [row["phase_slope_cycles_per_sample"] for row in offset12_metrics]
    signs = [1 if value is not None and value > 0 else
             -1 if value is not None and value < 0 else 0 for value in slopes]
    offset12_signs_ok = signs[0] != 0 and signs[0] == signs[1]
    offset12_pass = (offset12_rms_ok and offset12_coherence >= consistency_threshold and
                     offset12_signs_ok)
    offset12_result = "PASS" if offset12_pass else "FAIL"
    offset12_summary = analysis["gates"].get(
        "offset_plus_12_active_content_consistency_screen", {})
    _require_equal(offset12_summary.get("active_capture_count"), len(offset12_active),
                   "+12 active-content record count")
    _require_equal(offset12_summary.get("mean_removed_rms_above_floor"), offset12_rms_ok,
                   "+12 active RMS floor result")
    _compare_number(offset12_summary.get("minimum_lag1_coherence"), offset12_coherence,
                    "+12 minimum coherence")
    _require_equal(offset12_summary.get("required_lag1_coherence"), consistency_threshold,
                   "+12 required coherence")
    for index, slope in enumerate(slopes):
        _compare_number(offset12_summary.get("phase_slopes_cycles_per_sample", [None] * 2)[index],
                        slope, f"+12 phase slope {index + 1}")
    _require_equal(offset12_summary.get("phase_slope_signs_match_nonzero"), offset12_signs_ok,
                   "+12 phase-slope sign consistency")
    _require_equal(offset12_summary.get("result"), offset12_result,
                   "+12 descriptive active-content disposition")

    centered_screen = offset_screens["offset_0"]["result"]
    plus12_screen = offset_screens["offset_plus_12"]["result"]
    if centered_screen == "PASS" and plus12_screen == "PASS":
        expected_disposition = "BOTH_OFFSETS_CODE_AC_SCREENS_PASS"
    elif plus12_screen == "PASS" and centered_screen != "PASS":
        expected_disposition = "OFFSET_SENSITIVE_CODE_AC_RESPONSE"
    elif centered_screen == "PASS" and plus12_screen != "PASS":
        expected_disposition = "CENTERED_CODE_AC_SCREEN_ONLY_PASS"
    elif "INCONCLUSIVE" in (centered_screen, plus12_screen):
        expected_disposition = "NO_CODE_AC_SCREEN_PASS_CONTROL_RMS_INCONCLUSIVE"
    else:
        expected_disposition = "NO_CODE_AC_SCREEN_PASS"
    _require_equal(analysis.get("diagnostic_disposition"), expected_disposition,
                   "top-level diagnostic disposition")
    _require_equal(analysis.get("run_order_schema"), order.get("schema"),
                   "analysis run-order schema")
    _require_equal(analysis.get("capture_count"), 8, "analysis capture count")
    _require_equal(analysis.get("matched_pair_count"), 4, "analysis matched-pair count")
    _require_equal(analysis.get("capture_replicates_are_not_independent_samples"), True,
                   "analysis replicate warning")
    gates = analysis.get("gates", {})
    for key, value in {
            "acquisition_integrity": "PASS", "source_state_validation": "PASS",
            "execution_safe_off": "PASS", "rf_output_calibration": "NOT-ASSESSED",
            "sample_clock_calibration": "NOT-ASSESSED",
    }.items():
        _require_equal(gates.get(key), value, f"analysis {key} gate")
    _require_equal(gates.get("content_quality"),
                   "DESCRIPTIVE; no minimum diversity is folded into transport integrity",
                   "analysis content-quality scope")
    _require_equal(gates["commanded_source_state_ac_rms_screen"].get(
        "thresholds_are_screening_rules_not_significance_or_false_alarm_bounds"), True,
        "analysis threshold scope")
    _require_equal(analysis.get("analysis_result"), "PASS", "analysis result")

    probes = order.get("protocol_safety_probes", {})
    wrong_expired = probes.get("wrong_nonce_and_expired_token", {})
    duplicate = probes.get("duplicate_consumed_token", {})
    wrong_nonce = wrong_expired.get("wrong_nonce_rejection", {})
    expired = wrong_expired.get("expired_ready_rejection", {})
    if (wrong_expired.get("result") != "PASS" or wrong_expired.get("valid_go_sent") is not False or
            wrong_expired.get("source_port_opened") is not False or
            wrong_expired.get("usb_identity_sha256") != identities[receiver["board_alias"]] or
            wrong_nonce.get("result") != "PASS" or
            wrong_nonce.get("radio_off_verified") is not True or
            expired.get("result") != "PASS" or
            expired.get("radio_off_verified") is not True or
            duplicate.get("result") != "PASS" or duplicate.get("valid_go_sent") is not False or
            duplicate.get("radio_off_verified") is not True):
        raise ValueError("protocol negative/replay probes did not pass without valid GO")
    active_event_count = sum(row["source_mode"] == "bounded-active" for row in analyzed_rows)
    if active_event_count != plan.get("randomization", {}).get("bounded_active_events"):
        raise ValueError("bounded active event count differs from the preregistered limit")

    return {
        "schema": SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "PASS",
        "claim_class": "DERIVED-INDEPENDENT-REPLAY",
        "mission": plan.get("mission"),
        "preregistration_file": str(preregistration_path.relative_to(ROOT)),
        "preregistration_sha256": plan_hash,
        "installation_file": str(installation_path.relative_to(ROOT)),
        "installation_sha256": installation_hash,
        "run_order_file": str(run_order_path.relative_to(ROOT)),
        "run_order_sha256": run_order_hash,
        "primary_analysis_file": str(analysis_path.relative_to(ROOT)),
        "primary_analysis_sha256": analysis_hash,
        "restoration_file": str(restoration_path.relative_to(ROOT)),
        "restoration_sha256": restoration_hash,
        "method": {
            "implementation": "Python standard library only: json, hashlib, struct, zlib, math",
            "primary_modules_imported": False,
            "word_order": "little-endian uint32",
            "signed_a": "sign-extend bits 0..9",
            "signed_b": "sign-extend bits 10..19",
            "complex_convention": "I=A/512, Q=-B/512",
            "metrics": [
                "unique signed A/B pairs", "complex code mean",
                "mean-removed RMS", "lag-one coherence", "phase slope in cycles/sample",
            ],
            "maximum_float_difference": FLOAT_TOLERANCE,
        },
        "gates": {
            "frozen_plan_schema_hash_and_source_provenance": "PASS",
            "device_ports_usb_profiles_and_schedule_binding": "PASS",
            "receipt_paths_confined_to_repository_and_run_directory": "PASS",
            "nonfinite_json_numbers_rejected": "PASS",
            "all_eight_payload_hashes_and_crc32": "PASS",
            "all_eight_metric_rows_match_primary_analysis": "PASS",
            "four_registered_pair_ratios_match": "PASS",
            "analysis_summaries_and_gate_dispositions_recomputed": "PASS",
            "protocol_safety_probes": "PASS",
            "installation_exact_target_readback": "PASS",
            "restoration_exact_c_image_readback": "PASS",
            "final_a_b_c_radio_off": "PASS",
            "active_event_count": active_event_count,
            "plan_maximum_active_events": plan["randomization"]["bounded_active_events"],
        },
        "offset_screens": offset_screens,
        "pair_results": pair_results,
        "capture_results": analyzed_rows,
        "interpretation_boundary": (
            "Independent replay confirms payload/sidecar integrity and code-domain arithmetic. "
            "It does not establish RF causation or output, absolute frequency, sample rate, "
            "generic complex-I/Q semantics, or replication on another receiver."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--restoration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="new independent-verification JSON path; existing files are not overwritten")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        output.relative_to(ROOT.resolve())
        if output.exists():
            raise FileExistsError(f"refusing to overwrite verification receipt: {output}")
        report = verify(args.run_order, args.analysis, args.preregistration,
                        args.installation_checkpoint, args.restoration)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8", newline="\n")
    except (OSError, KeyError, IndexError, TypeError, ValueError, StopIteration) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": report["result"],
        "receipt": str(output),
        "capture_count": len(report["capture_results"]),
        "matched_pair_count": len(report["pair_results"]),
        "maximum_float_difference": max(
            row["primary_analysis_max_abs_float_difference"]
            for row in report["capture_results"]),
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
