"""Shared fail-closed validation for the RAW32 0.1.9 acquisition diagnostic."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from install_raw32_matched_receivers import _hash, _read_json, _source_status
from install_rawburst019_prepare_go_receivers import (
    _receiver_status, _repo_path,
)
from preregister_rawburst019_acqdiag import (
    IMPLEMENTATION_FILES, RESTORE_C_IMAGE, RESTORE_C_RECEIPT, SCHEMA,
    _validate_schedule,
)
from sdr8266.rawburst019_acqdiag import (
    CONTROL_RMS_FLOOR, EXPECTED_CAPTURES, EXPECTED_SAMPLE_COUNT,
    EXPECTED_RX_OFFSETS, MIN_ACTIVE_TO_OFF_RMS_RATIO,
    MIN_POSITIVE_CONTROL_COHERENCE,
)
from sdr8266.rawburst_capture import emergency_rawburst_off
from sdr8266.rawburst019 import emergency_rawburst019_off
from sdr8266.serialbench import validate_candidate_fingerprint

ROOT = Path(__file__).resolve().parents[1]
INSTALL_SCHEMA = "sdr8266-rawburst019-acqdiag-installation/1"
RUN_SCHEMA = "sdr8266-rawburst019-acqdiag-run-order/1"
RESTORE_SCHEMA = "sdr8266-rawburst019-acqdiag-restoration/1"


def _source_hash(path: Path) -> str:
    canonical = path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest().upper()


def _ports(plan: dict[str, Any]) -> dict[str, str]:
    values = plan.get("device_scope", {}).get("selected_ports")
    if not isinstance(values, dict) or set(values) != set("ABC"):
        raise ValueError("plan must bind selected ports for A/B/C")
    normalized = {alias: str(values[alias]) for alias in "ABC"}
    if len({port.casefold() for port in normalized.values()}) != 3:
        raise ValueError("plan A/B/C ports must be distinct")
    return normalized


def _identities(plan: dict[str, Any]) -> dict[str, str]:
    values = plan.get("usb_identity_sha256_by_alias")
    if (not isinstance(values, dict) or set(values) != set("ABC") or
            any(not isinstance(value, str) or len(value) != 64 for value in values.values()) or
            len(set(values.values())) != 3):
        raise ValueError("plan must bind three distinct USB identity fingerprints")
    return {alias: values[alias] for alias in "ABC"}


def _artifact(path: Path, reference: dict[str, Any], *, receipt: bool = False) -> Path:
    resolved = _repo_path(path, "plan artifact")
    expected_hash = reference.get("sha256", reference.get("image_sha256"))
    if not resolved.is_file() or _hash(resolved) != expected_hash:
        label = reference.get("file", reference.get("image_file"))
        raise ValueError(f"plan artifact changed or is missing: {label}")
    return resolved


def _validate_frozen_parameters(plan: dict[str, Any], ports: dict[str, str],
                                identities: dict[str, str]) -> None:
    receiver = plan.get("receiver_profile_during_run", {})
    expected_receiver = {
        "board_alias": "C", "firmware": "sdr8266-rawburst", "version": "0.1.9",
        "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
        "channel": 1, "sample_count": EXPECTED_SAMPLE_COUNT, "prefill": "0x5AA",
        "receiver_pll_offset_units": list(EXPECTED_RX_OFFSETS),
        "source_pll_offset_units": 0, "capture_encoding": "raw32-le-u32",
        "radio_off_after_each_capture": True, "ready_lease_ms": 1500,
        "sample_rate_hz_user_supplied": 40_000_000,
        "sample_rate_is_physical_measurement": False,
    }
    if any(receiver.get(key) != value for key, value in expected_receiver.items()):
        raise ValueError("receiver profile differs from the fixed 0.1.9 diagnostic protocol")

    source = plan.get("source_profile", {})
    expected_source = {
        "board_alias": "B", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
        "cpu_mhz": 80, "serial_baud": 115200, "channel": 1,
        "nominal_channel_center_mhz": 2412, "tone_k": 0,
        "apwr_code": 32, "ask_code": 63,
        "pulse_duration_ms": 30, "maximum_bounded_events": 4,
        "start_disabled": True, "absolute_rf_output_calibrated": False,
    }
    if (any(source.get(key) != value for key, value in expected_source.items()) or
            source.get("port_at_preflight") != ports["B"] or
            source.get("usb_identity_sha256") != identities["B"]):
        raise ValueError("source profile differs from the fixed stopped TX 0.1.18 protocol")

    scope = plan.get("device_scope", {})
    if (scope.get("esp32_s3_operation") is not False or
            scope.get("pico_or_esp8285_operation") is not False or
            scope.get("unassigned_ports_opened") is not False or
            scope.get("ports_are_locators") is not True):
        raise ValueError("device scope includes an excluded family or treats ports as identities")

    randomization = plan.get("randomization", {})
    if (randomization.get("seed") != 0xACD019 or
            randomization.get("captures") != EXPECTED_CAPTURES or
            randomization.get("matched_pairs") != 4 or
            randomization.get("bounded_active_events") != 4):
        raise ValueError("randomization and active-event limits differ from the fixed design")

    analysis = plan.get("fixed_analysis", {})
    expected_analysis = {
        "control_rms_floor_normalized": CONTROL_RMS_FLOOR,
        "positive_control_offset_units": 12,
        "positive_control_minimum_lag1_coherence": MIN_POSITIVE_CONTROL_COHERENCE,
        "minimum_active_to_off_rms_ratio": MIN_ACTIVE_TO_OFF_RMS_RATIO,
    }
    if any(analysis.get(key) != value for key, value in expected_analysis.items()):
        raise ValueError("declared analysis thresholds differ from the executable analyzer")


def validate_plan(plan_path: Path, plan: dict[str, Any], *, live: bool = False
                  ) -> tuple[dict[str, str], dict[str, str]]:
    plan_path = _repo_path(plan_path, "preregistration")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("diagnostic tools require the frozen NOT-RUN acquisition plan")
    ports, identities = _ports(plan), _identities(plan)
    _validate_frozen_parameters(plan, ports, identities)

    baseline_ref = plan.get("identity_baseline_plan", {})
    baseline_path = _repo_path(ROOT / str(baseline_ref.get("file", "")), "identity baseline")
    if not baseline_path.is_file() or _hash(baseline_path) != baseline_ref.get("sha256"):
        raise ValueError("durable A/B/C identity baseline is missing or changed")
    baseline = _read_json(baseline_path)
    expected = {
        "A": baseline["receivers"]["A"]["usb_identity_sha256"],
        "B": baseline["source_profile"]["usb_identity_sha256"],
        "C": baseline["receivers"]["C"]["usb_identity_sha256"],
    }
    if identities != expected:
        raise ValueError("plan identity fingerprints differ from the durable baseline")

    collection_ref = plan.get("preflight_collection_receipt", {})
    collection_path = _repo_path(ROOT / str(collection_ref.get("file", "")), "preflight collection")
    if not collection_path.is_file() or _hash(collection_path) != collection_ref.get("sha256"):
        raise ValueError("status-only preflight collection receipt changed")
    collection = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("selected_ports") != ports or
            collection.get("usb_identity_sha256_by_alias") != identities or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("failures") or collection.get("safe_off_failures")):
        raise ValueError("preflight collection does not prove the planned A/B/C radio-off profiles")
    preflight = plan.get("preflight_receipts")
    if not isinstance(preflight, dict) or set(preflight) != set("ABC"):
        raise ValueError("plan does not bind three board-specific preflight receipts")
    receipts: dict[str, dict[str, Any]] = {}
    for alias in "ABC":
        reference = preflight[alias]
        path = _repo_path(ROOT / str(reference.get("file", "")), f"Board {alias} preflight")
        if not path.is_file() or _hash(path) != reference.get("sha256"):
            raise ValueError(f"Board {alias} preflight receipt changed")
        value = _read_json(path)
        if (value.get("result") != "PASS" or
                value.get("claim_class") != "PHYSICAL-STATUS-ONLY" or
                value.get("device_alias") != f"Board {alias}" or
                value.get("port") != ports[alias] or
                value.get("usb_identity_sha256") != identities[alias] or
                value.get("capture_started") is not False or
                value.get("rf_stimulus_used") is not False or
                value.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} preflight is not a status-only safe-off identity receipt")
        receipts[alias] = value
    if identities != {alias: receipts[alias]["usb_identity_sha256"] for alias in "ABC"}:
        raise ValueError("collection and board-specific fingerprints differ")

    implementation = plan.get("implementation_file_sha256")
    if not isinstance(implementation, dict) or set(implementation) != set(IMPLEMENTATION_FILES):
        raise ValueError("plan implementation hash set differs from diagnostic toolchain")
    for relative, expected_hash in implementation.items():
        path = _repo_path(ROOT / relative, "implementation source")
        if not path.is_file() or _source_hash(path) != expected_hash:
            raise ValueError(f"preregistered implementation changed: {relative}")

    artifacts = plan.get("artifacts", {})
    target = artifacts.get("rawburst019_target", {})
    target_image = _artifact(ROOT / str(target.get("image_file", "")), target)
    target_receipt_path = _artifact(ROOT / str(target.get("receipt_file", "")),
                                    {"sha256": target.get("receipt_sha256")})
    target_receipt = _read_json(target_receipt_path)
    if (target.get("image_sha256") != _hash(target_image) or
            target.get("image_bytes") != target_image.stat().st_size or
            target_receipt.get("result") != "PASS" or
            target_receipt.get("sha256") != target.get("image_sha256") or
            target_receipt.get("bytes") != target_image.stat().st_size or
            target_receipt.get("specimen") != "rx-rawburst-raw32-prepare-go-0.1.9" or
            target_receipt.get("settings", {}).get("raw32_prepare_go") is not True or
            target_receipt.get("settings", {}).get("ready_lease_ms") != 1500):
        raise ValueError("target image/build receipt does not bind exact RAW32 0.1.9 READY/GO settings")
    map_ref = artifacts.get("raw32_map_receipt", {})
    map_path = _repo_path(ROOT / str(map_ref.get("file", "")), "RAW32 map receipt")
    if not map_path.is_file() or _hash(map_path) != map_ref.get("sha256"):
        raise ValueError("RAW32 linked map receipt changed")
    map_receipt = _read_json(map_path)
    if (map_receipt.get("result") != "PASS" or
            target_receipt.get("linked_map_receipt_sha256") != map_ref.get("sha256") or
            map_receipt.get("elf_sha256") != target_receipt.get("elf_sha256")):
        raise ValueError("RAW32 map/build receipts do not agree")
    restore = artifacts.get("restore_C", {})
    restore_image = _artifact(ROOT / str(restore.get("image_file", "")), restore)
    restore_receipt_path = _artifact(ROOT / str(restore.get("receipt_file", "")),
                                     {"sha256": restore.get("receipt_sha256")})
    restore_receipt = _read_json(restore_receipt_path)
    if (restore.get("image_file") != RESTORE_C_IMAGE or
            restore.get("receipt_file") != RESTORE_C_RECEIPT or
            restore_receipt.get("specimen") != "rx-rawburst-460800-0.1.5" or
            restore.get("image_bytes") != restore_image.stat().st_size or
            restore_receipt.get("result") != "PASS" or
            restore_receipt.get("sha256") != restore.get("image_sha256") or
            restore_receipt.get("bytes") != restore_image.stat().st_size):
        raise ValueError("Board C restore image/build receipt does not match")

    _validate_schedule(plan.get("schedule"))
    if live:
        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports, identities


def validate_restore_plan(plan_path: Path, plan: dict[str, Any]
                          ) -> tuple[dict[str, str], dict[str, str]]:
    """Validate only bindings needed to restore after experiment code changes."""
    _repo_path(plan_path, "preregistration")
    if plan.get("schema") != SCHEMA or plan.get("result") != "NOT-RUN":
        raise ValueError("restoration requires the exact frozen acquisition plan")
    ports, identities = _ports(plan), _identities(plan)
    baseline_ref = plan.get("identity_baseline_plan", {})
    baseline_path = _repo_path(ROOT / str(baseline_ref.get("file", "")), "identity baseline")
    if not baseline_path.is_file() or _hash(baseline_path) != baseline_ref.get("sha256"):
        raise ValueError("durable A/B/C identity baseline is missing or changed")
    baseline = _read_json(baseline_path)
    expected = {
        "A": baseline["receivers"]["A"]["usb_identity_sha256"],
        "B": baseline["source_profile"]["usb_identity_sha256"],
        "C": baseline["receivers"]["C"]["usb_identity_sha256"],
    }
    if identities != expected:
        raise ValueError("restore plan fingerprints differ from the durable A/B/C baseline")

    restore = plan.get("artifacts", {}).get("restore_C", {})
    if (restore.get("image_file") != RESTORE_C_IMAGE or
            restore.get("receipt_file") != RESTORE_C_RECEIPT):
        raise ValueError("restore plan does not select the exact Board C 0.1.5 recovery image")
    image = _artifact(ROOT / RESTORE_C_IMAGE, restore)
    build_receipt_path = _artifact(
        ROOT / RESTORE_C_RECEIPT, {"sha256": restore.get("receipt_sha256")})
    build_receipt = _read_json(build_receipt_path)
    if (restore.get("image_bytes") != image.stat().st_size or
            build_receipt.get("result") != "PASS" or
            build_receipt.get("sha256") != restore.get("image_sha256") or
            build_receipt.get("bytes") != image.stat().st_size or
            build_receipt.get("specimen") != "rx-rawburst-460800-0.1.5"):
        raise ValueError("exact Board C recovery image/build receipt does not validate")
    return ports, identities


def receiver_status(alias: str, port: str, identity: str, *, version: str,
                    baud: int) -> dict[str, Any]:
    status = _receiver_status(alias, port, identity, version=version, baud=baud)
    if version == "0.1.9":
        info = status.get("firmware", {})
        if (info.get("raw32_prepare_go") is not True or
                info.get("raw32_ready_lease_ms") != 1500):
            raise RuntimeError(f"Board {alias} lacks the exact RAW32 0.1.9 READY/GO profile")
    return status


def status_all_off(ports: dict[str, str], identities: dict[str, str], *,
                   receiver_c_version: str, receiver_c_baud: int) -> dict[str, Any]:
    statuses: dict[str, Any] = {}
    try:
        validate_candidate_fingerprint(ports["A"], identities["A"])
        off_a = emergency_rawburst_off(ports["A"], baud=115200)
        statuses["A"] = {
            "device_alias": "Board A", "port": ports["A"],
            "usb_identity_sha256": identities["A"], "firmware": off_a.get("firmware"),
            "radio_off_verified": off_a.get("radio_off_verified") is True,
            "result": "PASS" if off_a.get("radio_off_verified") is True else "FAIL",
        }
    except Exception as exc:
        statuses["A"] = {"result": "FAIL", "radio_off_verified": False,
                          "error": f"{type(exc).__name__}: {exc}"}
    try:
        validate_candidate_fingerprint(ports["B"], identities["B"])
        off_b = _source_status(ports["B"], action="estop", identity_sha256=identities["B"])
        statuses["B"] = off_b
    except Exception as exc:
        statuses["B"] = {"result": "FAIL", "radio_off_verified": False,
                          "error": f"{type(exc).__name__}: {exc}"}
    try:
        validate_candidate_fingerprint(ports["C"], identities["C"])
        if receiver_c_version == "0.1.9":
            off_c = emergency_rawburst019_off(
                ports["C"], baud=receiver_c_baud,
                expected_usb_identity_sha256=identities["C"])
        else:
            off_c = emergency_rawburst_off(ports["C"], baud=receiver_c_baud)
        statuses["C"] = {
            "device_alias": "Board C", "port": ports["C"],
            "host_baud": receiver_c_baud,
            "usb_identity_sha256": identities["C"], "firmware": off_c.get("firmware"),
            "radio_off_verified": off_c.get("radio_off_verified") is True,
            "result": "PASS" if off_c.get("radio_off_verified") is True else "FAIL",
        }
    except Exception as exc:
        statuses["C"] = {"result": "FAIL", "radio_off_verified": False,
                          "error": f"{type(exc).__name__}: {exc}"}
    return statuses


def all_off(statuses: dict[str, Any]) -> bool:
    return set(statuses) == set("ABC") and all(
        row.get("result") == "PASS" and row.get("radio_off_verified") is True
        for row in statuses.values())
