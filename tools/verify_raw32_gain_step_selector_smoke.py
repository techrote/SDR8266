#!/usr/bin/env python3
"""Independently verify the evidence chain for the RAW32 gain selector smoke.

This verifier is intentionally offline and imports no runner, serial, capture,
or campaign-analysis modules. It checks the manifest's byte hashes, the exact
source files at the smoke's recorded Git HEAD, identity-bound preflight,
profile readbacks, no-capture/no-TX scope, exact Board A restore, and final
radio-off evidence. A pass supports a selector/readback smoke only; it does
not show sample changes, calibrated gain, or absolute RF output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


TOOL_PATH = Path(__file__).resolve()
TOOL_REPO_ROOT = TOOL_PATH.parents[1]
DEFAULT_RECEIPT = Path(
    "evidence/physical/raw32-gain-step-selector-smoke-20261202/"
    "selector-smoke-20261202T151905Z/selector-smoke.json")
DEFAULT_MANIFEST = DEFAULT_RECEIPT.with_name("batch-manifest.json")

SCHEMA = "sdr8266-raw32-gain-step-selector-smoke/1"
MANIFEST_SCHEMA = "sdr8266-raw32-gain-step-selector-smoke-manifest/1"
RESTORE_SCHEMA = "sdr8266-raw32-gain-step-selector-restoration/1"
MISSION = "SDR8266-RX-RAW32-GAIN-STEP-SELECTOR-SMOKE"
HEX64 = re.compile(r"[0-9A-Fa-f]{64}\Z")
GIT_SHA = re.compile(r"[0-9a-f]{40}\Z")

# This is the exact source set recorded by the experimental runner. Keep the
# list here instead of importing that runner so this verifier remains an
# independent implementation.
PREREQUISITE_CODE = frozenset({
    "tools/run_raw32_gain_step_selector_smoke.py",
    "tools/run_raw32_gain_step.py",
    "tools/preregister_raw32_gain_step.py",
    "tools/run_raw32_longcode_bank_smoke.py",
    "tools/run_raw32_longcode_pilot.py",
    "tools/prepare_raw32_preflight.py",
    "tools/build_rawburst_gain_bank.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gain_step_capture.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "specimens/rawburst019gainstep/platformio.ini",
    "specimens/rawburst019gainstep/src/main.cpp",
    "tests/test_raw32_gain_step_selector_smoke.py",
})

EXPECTED_FILES = {
    "fresh_identity_and_off_preflight",
    "selector_smoke_receipt",
    "exact_restoration_receipt",
    "target_image",
    "target_build_receipt",
    "target_map_receipt",
    "restored_image",
    "restore_build_receipt",
}
EXPECTED_GAIN_WORDS = (6, 14, 22)


class VerificationError(ValueError):
    """The selector-smoke evidence failed an independent validation gate."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest().upper()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise VerificationError(f"could not read {label}: {exc}") from exc
    _need(isinstance(obj, dict), f"{label} must be a JSON object")
    return obj


def _repo_file(root: Path, value: Any, label: str) -> Path:
    _need(isinstance(value, str) and value.strip() != "",
          f"{label} path is missing")
    candidate = Path(value)
    candidate = candidate if candidate.is_absolute() else root / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise VerificationError(f"{label} path escapes repository root") from exc
    _need(resolved.is_file(), f"{label} file is missing: {value}")
    return resolved


def _sha_field(value: Any, label: str) -> str:
    _need(isinstance(value, str) and HEX64.fullmatch(value) is not None,
          f"{label} must be a SHA-256 hex digest")
    return value.upper()


def _utc_timestamp(value: Any, label: str) -> datetime:
    _need(isinstance(value, str) and value.strip() != "",
          f"{label} timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise VerificationError(f"{label} timestamp is invalid") from exc
    _need(parsed.tzinfo is not None and parsed.utcoffset() is not None,
          f"{label} timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _normalized_source_hash(data: bytes) -> str:
    # Match the runner's text-mode normalization: CRLF and bare CR become LF.
    text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return _sha256_bytes(text.encode("utf-8"))


def _git_source(root: Path, commit: str, relative_path: str) -> bytes:
    pure = PurePosixPath(relative_path)
    _need(not pure.is_absolute() and ".." not in pure.parts,
          f"unsafe prerequisite source path: {relative_path}")
    try:
        return subprocess.check_output(
            ["git", "show", f"{commit}:{pure.as_posix()}"],
            cwd=root, stderr=subprocess.PIPE)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = getattr(exc, "stderr", b"")
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", errors="replace").strip()
        raise VerificationError(
            f"cannot read prerequisite source at {commit}:{relative_path}: {detail or exc}") from exc


def _verify_prerequisite_sources(receipt: dict[str, Any], git_root: Path) -> None:
    commit = receipt.get("repository_head_at_start")
    _need(isinstance(commit, str) and GIT_SHA.fullmatch(commit) is not None,
          "repository_head_at_start must be a full Git commit SHA")
    sources = receipt.get("prerequisite_code_sha256_normalized_lf")
    _need(isinstance(sources, dict) and set(sources) == PREREQUISITE_CODE,
          "prerequisite source map differs from the exact recorded source set")
    for relative_path in sorted(PREREQUISITE_CODE):
        recorded = _sha_field(sources[relative_path], f"source hash for {relative_path}")
        actual = _normalized_source_hash(_git_source(git_root, commit, relative_path))
        _need(actual == recorded,
              f"prerequisite source hash mismatch at {commit}:{relative_path}")


def _verify_manifest_files(root: Path, manifest: dict[str, Any],
                           receipt_path: Path, restoration_path: Path,
                           preflight_path: Path) -> dict[str, dict[str, Any]]:
    files = manifest.get("files")
    _need(isinstance(files, list), "manifest files must be an array")
    by_role: dict[str, dict[str, Any]] = {}
    seen_paths: set[str] = set()
    for entry in files:
        _need(isinstance(entry, dict), "manifest file entry must be an object")
        role = entry.get("role")
        path_value = entry.get("path")
        _need(isinstance(role, str) and role not in by_role,
              "manifest file roles must be unique strings")
        _need(isinstance(path_value, str) and path_value not in seen_paths,
              "manifest file paths must be unique strings")
        seen_paths.add(path_value)
        path = _repo_file(root, path_value, f"manifest {role}")
        expected_size = entry.get("bytes")
        _need(isinstance(expected_size, int) and not isinstance(expected_size, bool) and
              expected_size >= 0 and path.stat().st_size == expected_size,
              f"manifest byte count mismatch for {role}")
        expected_sha = _sha_field(entry.get("sha256"), f"manifest {role} SHA-256")
        _need(_sha256_file(path) == expected_sha,
              f"manifest SHA-256 mismatch for {role}")
        by_role[role] = entry
    _need(set(by_role) == EXPECTED_FILES,
          "manifest file role set differs from the required evidence bundle")
    expected_paths = {
        "selector_smoke_receipt": receipt_path,
        "exact_restoration_receipt": restoration_path,
        "fresh_identity_and_off_preflight": preflight_path,
    }
    for role, expected in expected_paths.items():
        actual = _repo_file(root, by_role[role].get("path"), f"manifest {role}")
        _need(actual == expected.resolve(), f"manifest {role} path differs from its linked receipt")
    return by_role


def _profile_status_matches(entry: Any, alias: str, *, final: bool) -> bool:
    if not isinstance(entry, dict):
        return False
    if entry.get("result") != "PASS" or entry.get("radio_off_verified") is not True:
        return False
    status = entry.get("status")
    if not isinstance(status, dict) or status.get("radio_off_verified") is not True:
        return False
    info = status.get("firmware")
    if not isinstance(info, dict) or info.get("radio") != "off":
        return False
    if alias == "A":
        return (info.get("firmware") == "sdr8266-rawburst" and
                info.get("version") == "0.1.3" and info.get("chip") == "ESP8266EX" and
                info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0 and
                status.get("centered") is True and status.get("off_ack") == "OFF ok")
    if alias == "C":
        return (info.get("firmware") == "sdr8266-rawburst" and
                info.get("version") == "0.1.5" and info.get("chip") == "ESP8266EX" and
                info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0 and
                status.get("centered") is True and status.get("off_ack") == "OFF ok")
    status_info = status.get("firmware")
    return (alias == "B" and status.get("action") == "status" and
            status.get("shutdown_checks_passed") is True and
            status_info.get("firmware") == "sdr8266-tx-fixed-2412" and
            status_info.get("version") == "0.1.18" and
            status_info.get("chip") == "ESP8266EX" and status_info.get("channel") == 0 and
            status_info.get("tx_pll_offset_units") == 0 and
            status_info.get("tone_gate_off_readback") is True and
            status_info.get("pbus_teardown_ok") is True and
            status_info.get("manual_mode_off_readback") is True and
            status_info.get("wifi_off_readback") is True and
            status_info.get("tx_clock_readback") is False)


def _source_status_matches(status: Any) -> bool:
    if not isinstance(status, dict):
        return False
    info = status.get("firmware")
    if not isinstance(info, dict):
        return False
    return (status.get("result") == "PASS" and status.get("action") == "status" and
            status.get("claim_class") == "PHYSICAL" and
            status.get("device_alias") == "Board B" and
            status.get("radio_off_verified") is True and
            status.get("shutdown_checks_passed") is True and
            status.get("tx_clock_readback_available") is False and
            status.get("response") is None and
            status.get("scope") ==
            "identity-bound TX 0.1.18 status only; no ARM/START/ESTOP command" and
            info.get("firmware") == "sdr8266-tx-fixed-2412" and
            info.get("version") == "0.1.18" and info.get("chip") == "ESP8266EX" and
            info.get("channel") == 0 and info.get("center_mhz") == 0 and
            info.get("tx_pll_offset_units") == 0 and info.get("radio") == "off" and
            info.get("tx_window_ms") == 0 and info.get("shutdown_checks_passed") is True and
            info.get("tone_gate_off_readback") is True and
            info.get("pbus_teardown_ok") is True and
            info.get("manual_mode_off_readback") is True and
            info.get("wifi_off_readback") is True and
            info.get("tx_clock_disable_issued") is True and
            info.get("tx_clock_readback") is False)


def _verify_entry_binding(entry: Any, alias: str, identities: dict[str, str],
                          ports: dict[str, str], label: str,
                          *, require_fields: bool = False) -> None:
    _need(isinstance(entry, dict), f"{label} Board {alias} entry is missing")
    expected_fields = {
        "device_alias": f"Board {alias}",
        "port": ports[alias],
        "usb_identity_sha256": identities[alias],
    }
    for field, expected in expected_fields.items():
        if require_fields:
            _need(field in entry,
                  f"{label} Board {alias} is missing required {field}")
        if field in entry:
            _need(entry[field] == expected,
                  f"{label} Board {alias} {field} differs from the identity map")


def _verify_all_safe_off(snapshot: Any, label: str,
                         identities: dict[str, str], ports: dict[str, str]) -> None:
    _need(isinstance(snapshot, dict) and set(snapshot) == set("ABC") | {"all_off"} and
          snapshot.get("all_off") is True,
          f"{label} does not record all-off")
    for alias in "ABC":
        _verify_entry_binding(snapshot.get(alias), alias, identities, ports, label)
        _verify_entry_binding(snapshot[alias].get("status"), alias,
                              identities, ports, f"{label} status")
        _need(_profile_status_matches(snapshot.get(alias), alias, final=True),
              f"{label} Board {alias} status is not the expected radio-off profile")
        if alias == "B":
            stop = snapshot[alias].get("stop")
            _verify_entry_binding(stop, alias, identities, ports, f"{label} stop")
            _need(isinstance(stop, dict) and stop.get("result") == "PASS" and
                  stop.get("radio_off_verified") is True and
                  stop.get("shutdown_checks_passed") is True and
                  stop.get("firmware", {}).get("radio") == "off" and
                  stop.get("firmware", {}).get("tx_clock_readback") is False,
                  f"{label} Board B stop evidence is not safe-off")


def _parse_init(line: Any, gain_index: int) -> dict[str, str]:
    _need(isinstance(line, str), f"gain profile {gain_index} INIT wire line is missing")
    parts = line.split()
    _need(len(parts) >= 2 and parts[0] == "INIT" and parts[1] == "ok",
          f"gain profile {gain_index} wire line is not a successful INIT")
    fields: dict[str, str] = {}
    for token in parts[2:]:
        _need(token.count("=") == 1, f"gain profile {gain_index} has malformed INIT field")
        key, value = token.split("=", 1)
        _need(key and value and key not in fields,
              f"gain profile {gain_index} has an empty or duplicate INIT field")
        fields[key] = value
    expected = {
        "channel": "1", "lease_ms": "8000",
        "gain_profile_index": str(gain_index),
        "gain_profile_readback_verified": "true",
        "gain_pbus_b2_a1": "454", "gain_pbus_b3_a1": "0",
        "gain_pbus_b3_a2": str(EXPECTED_GAIN_WORDS[gain_index]),
        "gain_layout": "50462976", "rx_pll_offset_units": "0",
        "pll_offset_readback": "false",
    }
    _need(fields == expected, f"gain profile {gain_index} INIT fields differ from the fixed readback")
    return fields


def _verify_profiles(receipt: dict[str, Any], manifest: dict[str, Any]) -> None:
    section = receipt.get("selector_smoke")
    _need(isinstance(section, dict) and section.get("result") == "PASS" and
          section.get("capture_started") is False and section.get("tx_started") is False,
          "selector-smoke section did not pass with capture and TX disabled")
    profiles = section.get("profiles")
    _need(isinstance(profiles, list) and len(profiles) == 3,
          "selector smoke must record exactly three gain profiles")
    expected_indices = [0, 1, 2]
    for index, (profile, expected_word) in enumerate(zip(profiles, EXPECTED_GAIN_WORDS)):
        _need(isinstance(profile, dict) and profile.get("gain_index") == index and
              profile.get("result") == "PASS" and profile.get("capture_started") is False and
              profile.get("tx_started") is False and profile.get("off_ack") == "OFF ok",
              f"gain profile {index} did not pass the bounded source-off step")
        _parse_init(profile.get("init"), index)
        expected_values = {
            "gain_pbus_b2_a1": 454, "gain_pbus_b3_a1": 0,
            "gain_pbus_b3_a2": expected_word, "gain_layout": 50462976,
            "gain_profile_readback_verified": True,
        }
        info = profile.get("final_info")
        _need(isinstance(info, dict) and info.get("firmware") == "sdr8266-rawburst" and
              info.get("version") == "BANK32-GAIN-0.1.0" and
              info.get("chip") == "ESP8266EX" and info.get("radio") == "off" and
              info.get("channel") == 0 and info.get("gain_profile_index") == index and
              info.get("gain_profile_readback_verified") is True and
              info.get("gain_pbus_b2_a1") == 454 and info.get("gain_pbus_b3_a1") == 0 and
              info.get("gain_pbus_b3_a2") == expected_word and
              info.get("gain_layout") == 50462976 and
              info.get("rx_pll_offset_units") == 0 and
              info.get("rx_pll_offset_readback_available") is False,
              f"gain profile {index} final INFO does not match its INIT readback")
        values = {key: info.get(key) for key in expected_values}
        _need(values == expected_values,
              f"gain profile {index} JSON PBUS/layout readback differs from the fixed values")

    manifest_profiles = manifest.get("selector_profiles")
    _need(isinstance(manifest_profiles, list) and len(manifest_profiles) == 3,
          "manifest selector profiles must contain exactly three rows")
    for index, row in enumerate(manifest_profiles):
        expected_readback = {
            "gain_pbus_b2_a1": 454, "gain_pbus_b3_a1": 0,
            "gain_pbus_b3_a2": EXPECTED_GAIN_WORDS[index], "gain_layout": 50462976,
            "gain_profile_readback_verified": True,
        }
        _need(isinstance(row, dict) and row.get("gain_index") == index and
              row.get("result") == "PASS" and row.get("init") == profiles[index].get("init") and
              row.get("readback") == expected_readback and
              row.get("final_radio") == "off" and row.get("off_ack") == "OFF ok",
              f"manifest gain profile {index} differs from the physical smoke receipt")


def _verify_candidate_status(receipt: dict[str, Any]) -> None:
    candidate = receipt.get("candidate_status")
    info = candidate.get("firmware") if isinstance(candidate, dict) else None
    expected = {
        "firmware": "sdr8266-rawburst", "version": "BANK32-GAIN-0.1.0",
        "chip": "ESP8266EX", "flash_bytes": 4_194_304, "cpu_mhz": 80,
        "channel": 0, "radio": "off", "map_safe": True,
        "serial_baud": 115200, "raw32_capable": True,
        "raw32_gain_steps": True, "gain_profile_index": 0,
        "gain_profile_readback_verified": False,
        "gain_pbus_b2_a1": 0, "gain_pbus_b3_a1": 0,
        "gain_pbus_b3_a2": 0, "gain_layout": 0,
        "rx_pll_offset_units": 0,
    }
    _need(isinstance(candidate, dict) and candidate.get("result") == "PASS" and
          candidate.get("radio_off_verified") is True and isinstance(info, dict) and
          all(info.get(key) == value for key, value in expected.items()),
          "pre-INIT candidate status does not identify the exact radio-off gain image")


def _verify_artifacts(root: Path, receipt: dict[str, Any],
                      by_role: dict[str, dict[str, Any]]) -> tuple[str, str]:
    artifacts = receipt.get("artifacts")
    _need(isinstance(artifacts, dict), "artifact map is missing")
    target = artifacts.get("receiver_target")
    restore = artifacts.get("restore_A")
    _need(isinstance(target, dict) and isinstance(restore, dict),
          "target and restore artifacts must be recorded")

    file_role = {entry["path"]: entry for entry in by_role.values()}
    target_path = _repo_file(root, target.get("image_file"), "target image")
    target_sha = _sha_field(target.get("image_sha256"), "target image SHA-256")
    _need(target_path.stat().st_size == target.get("image_bytes") and
          _sha256_file(target_path) == target_sha,
          "target image bytes/hash differ from the smoke receipt")
    target_file = file_role.get(target.get("image_file"))
    _need(target_file is not None and target_file["role"] == "target_image" and
          target_file.get("sha256", "").upper() == target_sha,
          "manifest does not bind the exact target image")
    _need(target.get("firmware_version") == "BANK32-GAIN-0.1.0" and
          target.get("specimen") == "rawburst-bank32-gain-0.1.0",
          "target artifact is not the exact gain-step candidate")

    target_receipt_path = _repo_file(root, target.get("receipt_file"), "target build receipt")
    target_receipt_sha = _sha_field(target.get("receipt_sha256"), "target build receipt SHA-256")
    target_receipt = _read_json(target_receipt_path, "target build receipt")
    _need(_sha256_file(target_receipt_path) == target_receipt_sha and
          target_receipt.get("schema") == "sdr8266-rawburst-gain-bank-build/1" and
          target_receipt.get("result") == "PASS" and
          target_receipt.get("specimen") == target.get("specimen") and
          target_receipt.get("artifact_file") == target.get("image_file") and
          target_receipt.get("artifact_bytes") == target.get("image_bytes") and
          target_receipt.get("artifact_sha256", "").upper() == target_sha and
          target_receipt.get("image_header_and_checksum") == "PASS" and
          target_receipt.get("physical_execution") == "NOT-RUN",
          "target build receipt does not bind the exact compile-only candidate")
    _need(target_file is not None and
          file_role.get(target.get("receipt_file"), {}).get("role") == "target_build_receipt" and
          file_role[target.get("receipt_file")].get("sha256", "").upper() == target_receipt_sha,
          "manifest does not bind the target build receipt")

    target_map_path = _repo_file(root, target.get("map_receipt_file"), "target map receipt")
    target_map_sha = _sha_field(target.get("map_receipt_sha256"), "target map receipt SHA-256")
    target_map = _read_json(target_map_path, "target map receipt")
    _need(_sha256_file(target_map_path) == target_map_sha and
          target_map.get("schema") == "sdr8266-rawburst-bank-runtime-map/1" and
          target_map.get("result") == "PASS" and
          target_receipt.get("map_receipt_file") == target.get("map_receipt_file") and
          target_receipt.get("map_receipt_sha256", "").upper() == target_map_sha,
          "target map receipt differs from the passing build receipt")
    _need(file_role.get(target.get("map_receipt_file"), {}).get("role") == "target_map_receipt" and
          file_role[target.get("map_receipt_file")].get("sha256", "").upper() == target_map_sha,
          "manifest does not bind the target map receipt")

    restore_path = _repo_file(root, restore.get("image_file"), "restore image")
    restore_sha = _sha_field(restore.get("image_sha256"), "restore image SHA-256")
    _need(restore_path.stat().st_size == restore.get("image_bytes") and
          _sha256_file(restore_path) == restore_sha,
          "restore image bytes/hash differ from the smoke receipt")
    _need(restore.get("specimen") == "rx-rawburst-0.1.3" and
          restore_sha == "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE",
          "restore artifact is not the pinned exact Board A 0.1.3 image")
    _need(file_role.get(restore.get("image_file"), {}).get("role") == "restored_image" and
          file_role[restore.get("image_file")].get("sha256", "").upper() == restore_sha,
          "manifest does not bind the exact restore image")
    restore_receipt_path = _repo_file(root, restore.get("receipt_file"), "restore build receipt")
    restore_receipt_sha = _sha_field(restore.get("receipt_sha256"), "restore build receipt SHA-256")
    restore_receipt = _read_json(restore_receipt_path, "restore build receipt")
    _need(_sha256_file(restore_receipt_path) == restore_receipt_sha,
          "restore build receipt hash mismatch")
    # This older pinned build receipt predates a schema field. Its specimen,
    # exact bytes/hash, and passing image check are the durable identity.
    _need(restore_receipt.get("result") == "PASS" and
          restore_receipt.get("specimen") == "rx-rawburst-0.1.3" and
          restore_receipt.get("bytes") == restore.get("image_bytes") and
          restore_receipt.get("sha256", "").upper() == restore_sha and
          restore_receipt.get("image_header_and_checksum") == "PASS",
          "restore build receipt does not bind the exact recovery image")
    _need(file_role.get(restore.get("receipt_file"), {}).get("role") == "restore_build_receipt" and
          file_role[restore.get("receipt_file")].get("sha256", "").upper() == restore_receipt_sha,
          "manifest does not bind the restore build receipt")
    return target_sha, restore_sha


def verify_batch(root: Path, receipt_path: Path, manifest_path: Path,
                 *, git_root: Path | None = None) -> dict[str, Any]:
    """Validate a selector smoke receipt and return a compact PASS summary."""
    root = root.resolve()
    git_root = (git_root or root).resolve()
    receipt_path = receipt_path.resolve()
    manifest_path = manifest_path.resolve()
    for path, label in ((receipt_path, "smoke receipt"), (manifest_path, "batch manifest")):
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise VerificationError(f"{label} is outside repository root") from exc
    receipt = _read_json(receipt_path, "selector smoke receipt")
    manifest = _read_json(manifest_path, "batch manifest")
    _need(receipt.get("schema") == SCHEMA and receipt.get("mission") == MISSION and
          receipt.get("result") == "PASS" and receipt.get("phase") == "COMPLETE" and
          receipt.get("failure") is None,
          "smoke receipt is not a completed passing selector smoke")
    _need(receipt.get("claim_class") == "SOURCE-OFF-FIRMWARE-RUNTIME-SMOKE" and
          receipt.get("scope", {}).get("absolute_rf_output_measured") is False,
          "smoke claim class/scope is not the bounded source-off runtime smoke")
    _need(receipt.get("repository_head_at_start") == manifest.get("repository_head_at_start"),
          "receipt and manifest record different source commits")
    _verify_prerequisite_sources(receipt, git_root)

    preflight = receipt.get("preflight")
    _need(isinstance(preflight, dict), "identity-bound preflight link is missing")
    preflight_path = _repo_file(root, preflight.get("collection_file"), "preflight collection")
    preflight_sha = _sha_field(preflight.get("collection_sha256"), "preflight collection SHA-256")
    collection = _read_json(preflight_path, "preflight collection")
    smoke_started = _utc_timestamp(receipt.get("created_utc"), "smoke created_utc")
    preflight_created = _utc_timestamp(preflight.get("created_utc"), "preflight created_utc")
    collection_created = _utc_timestamp(collection.get("created_utc"),
                                        "preflight collection created_utc")
    recorded_age = preflight.get("age_seconds_at_start")
    max_age = preflight.get("max_age_seconds")
    timestamp_age = (smoke_started - preflight_created).total_seconds()
    _need(preflight_created == collection_created and
          isinstance(recorded_age, (int, float)) and not isinstance(recorded_age, bool) and
          math.isfinite(recorded_age) and 0 <= recorded_age <= 1800 and
          max_age == 1800 and timestamp_age >= 0 and
          abs(timestamp_age - recorded_age) <= 2.0,
          "preflight timestamps/age do not satisfy the recorded 30-minute gate")
    _need(_sha256_file(preflight_path) == preflight_sha and
          collection.get("schema") == "sdr8266-raw32-preflight-collection/1" and
          collection.get("result") == "PASS" and
          collection.get("all_devices_radio_off_verified") is True and
          collection.get("preflight_profiles_passed") is True and
          isinstance(collection.get("preflight_safe_off"), dict) and
          set(collection["preflight_safe_off"]) == set("ABC") and
          all(collection["preflight_safe_off"][a].get("result") == "PASS" and
              collection["preflight_safe_off"][a].get("radio_off_verified") is True
              for a in "ABC") and
          collection.get("selected_ports") == {"A": "COM21", "B": "COM24", "C": "COM12"},
          "identity/off preflight collection did not pass its fixed three-board gate")
    identities = receipt.get("usb_identity_sha256_by_alias")
    expected_ports = {"A": "COM21", "B": "COM24", "C": "COM12"}
    _need(isinstance(identities, dict) and set(identities) == set("ABC") and
          all(HEX64.fullmatch(str(identities[a])) is not None for a in "ABC") and
          len(set(identities.values())) == 3,
          "smoke receipt must bind three distinct board identity fingerprints")
    ports = receipt.get("ports")
    _need(ports == expected_ports and preflight.get("ports_at_preflight") == expected_ports,
          "smoke ports differ from the recorded initial three-board locator map")
    _need(collection.get("usb_identity_sha256_by_alias") == identities,
          "preflight collection fingerprints differ from the smoke identity map")
    _need(collection.get("receipts") == {a: f"board-{a.lower()}.json" for a in "ABC"},
          "preflight collection does not link exactly the Board A/B/C receipts")
    safe_off_preflight = collection.get("preflight_safe_off")
    _need(isinstance(safe_off_preflight, dict) and set(safe_off_preflight) == set("ABC"),
          "preflight safe-off map must bind exactly Boards A/B/C")
    for alias in "ABC":
        safe_entry = safe_off_preflight[alias]
        _verify_entry_binding(safe_entry, alias, identities, expected_ports,
                              "preflight safe-off", require_fields=True)
        _need(safe_entry.get("result") == "PASS" and
              safe_entry.get("radio_off_verified") is True and
              isinstance(safe_entry.get("status"), dict) and
              safe_entry["status"].get("radio_off_verified") is True and
              safe_entry["status"].get("firmware", {}).get("radio") == "off" and
              isinstance(safe_entry.get("attempts"), list) and safe_entry["attempts"],
              f"preflight safe-off Board {alias} did not pass")
        for attempt_entry in safe_entry["attempts"]:
            _need(isinstance(attempt_entry, dict) and attempt_entry.get("result") == "PASS" and
                  isinstance(attempt_entry.get("status"), dict) and
                  attempt_entry["status"].get("radio_off_verified") is True and
                  attempt_entry["status"].get("firmware", {}).get("radio") == "off",
                  f"preflight safe-off Board {alias} contains a failed attempt")
    board_receipts = preflight.get("board_receipts")
    _need(isinstance(board_receipts, dict) and set(board_receipts) == set("ABC"),
          "smoke receipt must bind all three detailed preflight receipts")
    for alias, version, firmware_name, cpu, baud in (
            ("A", "0.1.3", "sdr8266-rawburst", 80, 115200),
            ("B", "0.1.18", "sdr8266-tx-fixed-2412", 80, 115200),
            ("C", "0.1.5", "sdr8266-rawburst", 160, 460800)):
        binding = board_receipts[alias]
        _need(isinstance(binding, dict), f"Board {alias} preflight file binding is missing")
        board_path = _repo_file(root, binding.get("file"), f"Board {alias} preflight")
        board_sha = _sha_field(binding.get("sha256"), f"Board {alias} preflight SHA-256")
        board = _read_json(board_path, f"Board {alias} preflight")
        info = board.get("firmware")
        board_created = _utc_timestamp(board.get("created_utc"),
                                       f"Board {alias} preflight created_utc")
        _need(board_created <= collection_created,
              f"Board {alias} preflight receipt is newer than its collection")
        _verify_entry_binding(board.get("preflight_safe_off"), alias, identities,
                              expected_ports, f"Board {alias} detailed preflight safe-off",
                              require_fields=True)
        _need(_sha256_file(board_path) == board_sha and
              board.get("preflight_safe_off") == safe_off_preflight[alias] and
              Path(collection.get("receipts", {}).get(alias, "")).name == board_path.name and
              board.get("result") == "PASS" and board.get("capture_started") is False and
              board.get("rf_stimulus_used") is False and
              board.get("usb_identity_sha256") == identities[alias] and
              board.get("port") == expected_ports[alias] and
              board.get("device_alias") == f"Board {alias}" and
              board.get("radio_off_verified_at_collection_end") is True and
              isinstance(info, dict) and info.get("firmware") == firmware_name and
              info.get("version") == version and info.get("chip") == "ESP8266EX" and
              info.get("cpu_mhz") == cpu and info.get("channel") == 0 and
              info.get("radio") == "off" and board.get("host_serial", {}).get("baud") == baud,
              f"Board {alias} preflight identity/firmware/off profile mismatch")
    _need((manifest.get("schema") == MANIFEST_SCHEMA and
           manifest.get("mission") == MISSION and manifest.get("result") == "PASS" and
           manifest.get("claim_class") == receipt.get("claim_class") and
           manifest.get("created_utc") == receipt.get("created_utc") and
           manifest.get("completed_utc") == receipt.get("completed_utc")),
          "batch manifest does not identify the same passing smoke run")
    manifest_preflight = manifest.get("preflight")
    _need(isinstance(manifest_preflight, dict) and
          manifest_preflight.get("collection_sha256", "").upper() == preflight_sha and
          manifest_preflight.get("created_utc") == preflight.get("created_utc") and
          manifest_preflight.get("ports") == expected_ports and
          manifest_preflight.get("usb_identity_sha256_by_alias") == identities,
          "manifest preflight identity/collection binding differs from the smoke receipt")

    for section_name in ("initial_safe_off", "final_safe_off"):
        section = receipt.get(section_name)
        _verify_all_safe_off(section, section_name, identities, expected_ports)
    _verify_candidate_status(receipt)
    _verify_profiles(receipt, manifest)
    _need(receipt.get("capture_started") is False and receipt.get("tx_started") is False and
          receipt.get("target_flash_attempted") is True and
          receipt.get("scope", {}).get("capture_started") is False and
          receipt.get("scope", {}).get("tx_arm_or_start_command_issued") is False and
          receipt.get("scope", {}).get("only_board_A_flashed") is True and
          receipt.get("scope", {}).get("board_B_or_C_flashed") is False and
          receipt.get("scope", {}).get("receiver_alias") == "A" and
          receipt.get("scope", {}).get("source_alias") == "B" and
          receipt.get("scope", {}).get("status_only_alias") == "C" and
          receipt.get("selector_smoke", {}).get("scope") ==
          "explicit gain 0/1/2 INIT readback; receiver OFF between profiles; source status-only",
          "smoke receipt does not prove the fixed no-capture/no-TX board scope")
    source_before = receipt.get("selector_smoke", {}).get("source_before")
    source_after = receipt.get("selector_smoke", {}).get("source_after")
    _need(_source_status_matches(source_before) and _source_status_matches(source_after),
          "Board B source status before/after selector steps is not a safe status-only profile")
    target_flash = receipt.get("target_flash")
    target_flash_payload = target_flash.get("flash", {}) if isinstance(target_flash, dict) else {}
    target_flash_readback = (target_flash_payload.get("readback", {})
                             if isinstance(target_flash_payload, dict) else {})
    _need(isinstance(target_flash, dict) and target_flash.get("result") == "PASS" and
          target_flash.get("board_alias") == "A" and target_flash.get("port") == expected_ports["A"] and
          target_flash.get("usb_identity_sha256") == identities["A"] and
          target_flash_payload.get("write_verify") == "PASS" and
          target_flash_payload.get("readback_sha256_check") == "PASS" and
          target_flash_readback.get("readback_sha256", "").upper() ==
          target_flash_payload.get("image_sha256", "").upper() and
          target_flash_readback.get("readback_bytes") == target_flash_payload.get("image_bytes") and
          target_flash_readback.get("esptool", {}).get("returncode") == 0 and
          target_flash_payload.get("write_command", {}).get("returncode") == 0,
          "target flash/readback does not bind the identity-matched Board A image")
    target_flash_artifact = target_flash.get("artifact", {})
    _need(target_flash_artifact.get("image_file") == target_flash_payload.get("image_file") and
          target_flash_artifact.get("image_bytes") == target_flash_payload.get("image_bytes") and
          target_flash_artifact.get("image_sha256", "").upper() ==
          target_flash_payload.get("image_sha256", "").upper() and
          target_flash_artifact.get("firmware_version") == "BANK32-GAIN-0.1.0",
          "target flash command artifact differs from its pinned build artifact")
    initial_readback = receipt.get("initial_A_application_readback")
    _need(isinstance(initial_readback, dict) and initial_readback.get("result") == "PASS" and
          initial_readback.get("expected_bytes") == initial_readback.get("readback_bytes") and
          initial_readback.get("expected_sha256", "").upper() ==
          initial_readback.get("readback_sha256", "").upper(),
          "initial Board A application image readback did not match")

    manifest_files = manifest.get("files")
    _need(isinstance(manifest_files, list), "manifest files must be an array")
    restoration_rows = [row for row in manifest_files
                        if isinstance(row, dict) and row.get("role") == "exact_restoration_receipt"]
    _need(len(restoration_rows) == 1, "manifest must bind exactly one restoration receipt")
    restoration_path = _repo_file(root, restoration_rows[0].get("path"), "restoration receipt")
    by_role = _verify_manifest_files(root, manifest, receipt_path, restoration_path, preflight_path)
    # Fill the restoration path after the manifest's file table is verified.
    restoration_entry = by_role["exact_restoration_receipt"]
    _need(_repo_file(root, restoration_entry.get("path"), "restoration receipt") == restoration_path,
          "manifest restoration path changed during validation")
    restoration_sha = _sha_field(receipt.get("restoration_sha256"), "restoration receipt SHA-256")
    _need(receipt.get("restoration_file") == restoration_entry.get("path") and
          restoration_entry.get("sha256", "").upper() == restoration_sha,
          "smoke receipt does not link the manifest restoration receipt")
    restoration = _read_json(restoration_path, "restoration receipt")
    _need(restoration.get("schema") == RESTORE_SCHEMA and
          restoration.get("mission") == MISSION and restoration.get("result") == "PASS" and
          restoration.get("restore_exact_verified") is True and
          restoration.get("all_devices_radio_off_verified") is True and
          restoration.get("smoke_receipt_file") == receipt_path.resolve().relative_to(root).as_posix(),
          "restoration receipt did not pass exact-image and all-off gates")
    attempts = restoration.get("attempts")
    _need(isinstance(attempts, list) and len(attempts) == 1,
          "restoration must contain exactly one completed recovery attempt")
    attempt = attempts[0]
    _need(isinstance(attempt, dict) and attempt.get("attempt_index") ==
          restoration.get("latest_attempt_index") == 1 and attempt.get("result") == "PASS" and
          attempt.get("restore_exact_verified") is True and
          attempt.get("target_flash_attempted_before_restore") is True and
          attempt.get("smoke_checkpoint_sha256", "").upper() ==
          receipt.get("pre_restore_smoke_sha256", "").upper(),
          "restoration attempt does not link the target-flash and pre-restore checkpoint")
    restore_readback = attempt.get("restore_readback")
    restore_artifact = restoration.get("restore_artifact")
    _need(isinstance(restore_readback, dict) and isinstance(restore_artifact, dict) and
          restore_artifact.get("image_file") == receipt.get("artifacts", {}).get("restore_A", {}).get("image_file") and
          restore_artifact.get("image_sha256", "").upper() ==
          receipt.get("artifacts", {}).get("restore_A", {}).get("image_sha256", "").upper() and
          restore_readback.get("readback_bytes") == restore_artifact.get("image_bytes") and
          restore_readback.get("readback_sha256", "").upper() ==
          restore_artifact.get("image_sha256", "").upper() and
          restore_readback.get("esptool", {}).get("returncode") == 0 and
          attempt.get("restore_flash", {}).get("image_file") == restore_artifact.get("image_file") and
          attempt.get("restore_flash", {}).get("image_bytes") == restore_artifact.get("image_bytes") and
          attempt.get("restore_flash", {}).get("image_sha256", "").upper() ==
          restore_artifact.get("image_sha256", "").upper() and
          attempt.get("restore_flash", {}).get("write_verify") == "PASS" and
          attempt.get("restore_flash", {}).get("readback_sha256_check") == "PASS",
          "restoration does not prove an exact Board A image readback")
    _verify_all_safe_off(restoration.get("final_safe_off"), "restoration final_safe_off",
                         identities, expected_ports)
    _need(receipt.get("restoration_result") == "PASS" and
          receipt.get("restored_exact_A_image") is True and
          receipt.get("all_devices_radio_off_verified") is True and
          receipt.get("final_safe_off", {}).get("all_off") is True,
          "smoke receipt final restoration/safe-off summary failed")

    target_sha, restore_sha = _verify_artifacts(root, receipt, by_role)
    _need(initial_readback.get("expected_sha256", "").upper() == restore_sha and
          receipt.get("initial_A_application_readback", {}).get("expected_bytes") ==
          receipt.get("artifacts", {}).get("restore_A", {}).get("image_bytes"),
          "initial Board A readback does not match the exact pinned restore artifact")
    target = manifest.get("target")
    _need(isinstance(target, dict) and target.get("firmware_version") == "BANK32-GAIN-0.1.0" and
          target.get("sha256", "").upper() == target_sha and
          target.get("bytes") == receipt["artifacts"]["receiver_target"].get("image_bytes") and
          target.get("flash_result") == "PASS",
          "manifest target summary differs from the target artifact")
    _verify_manifest_board_summaries(manifest)
    return {
        "schema": "sdr8266-raw32-gain-step-selector-smoke-independent-verification/1",
        "result": "PASS",
        "receipt": receipt_path.resolve().relative_to(root).as_posix(),
        "manifest": manifest_path.resolve().relative_to(root).as_posix(),
        "repository_head_at_start": receipt["repository_head_at_start"],
        "profile_readbacks": list(EXPECTED_GAIN_WORDS),
        "capture_started": False,
        "tx_started": False,
        "restored_image_sha256": restore_sha,
        "final_all_off": True,
        "interpretation": "profile selection and firmware-reported PBUS/layout readbacks only",
        "safe_off_identity_limit": (
            "Initial/final per-action safe-off wrappers are alias-keyed but omit their own port and "
            "USB fingerprint fields; the verifier binds the alias map through the fresh detailed "
            "preflight and exact pinned runner source, not through a per-call identity field."),
    }


def _verify_manifest_board_summaries(manifest: dict[str, Any]) -> None:
    boards = manifest.get("boards")
    expected = {
        "A": {"firmware": "sdr8266-rawburst", "version": "0.1.3",
              "initial_application_readback": "PASS",
              "target_flashed": True, "exact_restore_verified": True, "final_radio_off": True},
        "B": {"firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
              "flashed": False, "tx_started": False,
              "final_radio_off": True},
        "C": {"firmware": "sdr8266-rawburst", "version": "0.1.5",
              "flashed": False, "capture_started": False,
              "final_radio_off": True},
    }
    _need(isinstance(boards, dict) and set(boards) == set(expected),
          "manifest board summary must bind exactly Boards A/B/C")
    for alias, values in expected.items():
        _need(isinstance(boards.get(alias), dict) and boards[alias] == values,
              f"manifest Board {alias} summary differs from the fixed smoke scope")
    scope = manifest.get("scope")
    _need(isinstance(scope, dict) and scope.get("capture_started") is False and
          scope.get("tx_started") is False and
          scope.get("tx_arm_or_start_command_issued") is False and
          scope.get("absolute_rf_output_measured") is False,
          "manifest scope does not retain the no-capture/no-TX/no-calibration limit")
    restoration = manifest.get("restoration")
    _need(isinstance(restoration, dict) and restoration.get("result") == "PASS" and
          restoration.get("exact_A_image_readback") is True and
          restoration.get("all_devices_radio_off_verified") is True and
          restoration.get("readback_sha256", "").upper() ==
          "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE" and
          restoration.get("final_safe_off", {}).get("all_off") is True,
          "manifest restoration/off summary is not the fixed PASS evidence")
    _need(manifest.get("scope", {}).get("finding") ==
          "Firmware profile selection and reported PBUS/layout readbacks only; no sample or RF-output comparison.",
          "manifest overstates the selector smoke finding")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=TOOL_REPO_ROOT,
                        help="repository root containing the evidence paths")
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT,
                        help="selector-smoke JSON path, relative to --root by default")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST,
                        help="batch-manifest JSON path, relative to --root by default")
    parser.add_argument("--git-root", type=Path, default=None,
                        help="Git checkout used to read repository_head_at_start")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    receipt_path = args.receipt if args.receipt.is_absolute() else root / args.receipt
    manifest_path = args.manifest if args.manifest.is_absolute() else root / args.manifest
    try:
        summary = verify_batch(root, receipt_path, manifest_path, git_root=args.git_root)
    except VerificationError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
