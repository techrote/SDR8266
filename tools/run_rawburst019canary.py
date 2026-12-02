#!/usr/bin/env python3
"""One-shot, identity-bound Board A RAW32 serializer canary with exact restore."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "rawburst019canary"
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(SPECIMEN / "tools"))

from install_raw32_matched_receivers import _install_image  # noqa: E402
from sdr8266 import rawburst_capture  # noqa: E402
from sdr8266.rawburst_capture import (  # noqa: E402
    emergency_rawburst_off,
    identify_rawburst_port,
)
from sdr8266.serialbench import (  # noqa: E402
    candidates,
    hardware_id_fingerprint,
    validate_candidate_fingerprint,
)
from sdr8266.txcontrol import operate_tx_fixture  # noqa: E402
from rawburst019canary_tool import CanaryError, EXPECTED_WORDS, run_canary  # noqa: E402

SCHEMA = "sdr8266-rawburst019canary-run/1"
CONFIRMATION = "RUN-RAWBURST019-TARGET-CANARY"
MAX_PREFLIGHT_AGE_S = 30 * 60
PREFLIGHT_FUTURE_TOLERANCE_S = 30
TARGET_VERSION = "0.1.9-canary.1"
CANARY_BAUD = 115200
RESTORE_IMAGE = Path("dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin")
RESTORE_RECEIPT = Path("evidence/build/rx-rawburst-0.1.3.json")
RESTORE_SHA256 = "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE"
RESTORE_RECEIPT_SHA256 = "56CCCD258D2ABBC46B7F40CE4E2794106E0291991F7B41485FBBA891D16E6F62"
RESTORE_BYTES = 284304
BUILD_RECEIPT = SPECIMEN / "qualification-build-receipt.json"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{label} has no UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} has an invalid timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{label} timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _repo_file(value: str | Path, label: str) -> Path:
    path = Path(value)
    resolved = (path if path.is_absolute() else ROOT / path).resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} escapes the repository") from exc
    return resolved


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _head() -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                            capture_output=True, check=True, text=True, timeout=10)
    value = result.stdout.strip()
    if len(value) != 40:
        raise RuntimeError("could not bind the preflight to a full Git commit")
    return value


def _git_committed_bytes(path: Path, commit: str) -> bytes:
    relative = _relative(path)
    result = subprocess.run(["git", "show", f"{commit}:{relative}"], cwd=ROOT,
                            capture_output=True, check=False, timeout=10)
    if result.returncode != 0:
        raise ValueError(f"preflight input is not present in committed tree: {relative}")
    return result.stdout


def _commit_is_ancestor(ancestor: str, descendant: str) -> bool:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant], cwd=ROOT,
        capture_output=True, check=False, timeout=10,
    )
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise RuntimeError("could not verify target build source revision ancestry")


def _require_committed(path: Path, commit: str,
                       committed_bytes: Callable[[Path, str], bytes]) -> str:
    current = path.read_bytes()
    frozen = committed_bytes(path, commit)
    if current != frozen:
        raise ValueError(f"preflight file differs from its committed bytes: {_relative(path)}")
    return _sha256_bytes(current)


def _profile_receipt(alias: str, receipt: dict[str, Any], port: str,
                     identity: str) -> None:
    if (receipt.get("result") != "PASS" or
            receipt.get("device_alias") != f"Board {alias}" or
            receipt.get("port") != port or
            str(receipt.get("usb_identity_sha256", "")).upper() != identity.upper() or
            receipt.get("capture_started") is not False or
            receipt.get("rf_stimulus_used") is not False or
            receipt.get("radio_off_verified_at_collection_end") is not True or
            receipt.get("preflight_safe_off", {}).get("result") != "PASS" or
            receipt.get("preflight_safe_off", {}).get("radio_off_verified") is not True):
        raise ValueError(f"Board {alias} receipt is not a committed status-only off profile")
    firmware = receipt.get("firmware")
    if not isinstance(firmware, dict):
        raise ValueError(f"Board {alias} receipt has no firmware identity")
    if alias in {"A", "C"}:
        version, cpu, baud = (("0.1.3", 80, 115200) if alias == "A"
                             else ("0.1.5", 160, 460800))
        if (firmware.get("firmware") != "sdr8266-rawburst" or
                firmware.get("version") != version or firmware.get("cpu_mhz") != cpu or
                receipt.get("host_serial", {}).get("baud") != baud or
                firmware.get("chip") != "ESP8266EX" or
                firmware.get("flash_bytes") != 4_194_304 or
                firmware.get("channel") != 0 or firmware.get("rx_pll_offset_units") != 0 or
                firmware.get("map_safe") is not True or firmware.get("radio") != "off"):
            raise ValueError(f"Board {alias} preflight profile is not RAWBURST {version}/off")
    else:
        capabilities = set(str(firmware.get("capabilities", "")).split(","))
        if (receipt.get("action") != "status" or
                receipt.get("radio_off_verified") is not True or
                receipt.get("shutdown_checks_passed") is not True or
                firmware.get("firmware") != "sdr8266-tx-fixed-2412" or
                firmware.get("version") != "0.1.18" or
                firmware.get("chip") != "ESP8266EX" or
                firmware.get("flash_bytes") != 4_194_304 or
                firmware.get("channel") != 0 or firmware.get("center_mhz") != 0 or
                firmware.get("tx_pll_offset_units") != 0 or firmware.get("radio") != "off" or
                firmware.get("tone_gate_off_readback") is not True or
                firmware.get("tx_clock_readback") is not False or
                firmware.get("wifi_off_readback") is not True or
                firmware.get("shutdown_checks_passed") is not True or
                "rawburst-window" not in capabilities):
            raise ValueError("Board B preflight profile is not the stopped TX 0.1.18 status profile")


def validate_preflight(
    collection_path: Path,
    *,
    now: datetime | None = None,
    commit: str | None = None,
    require_fresh: bool = True,
    committed_bytes: Callable[[Path, str], bytes] = _git_committed_bytes,
) -> dict[str, Any]:
    """Validate an exact committed A/B/C preflight and optionally its 30-minute age."""
    path = _repo_file(collection_path, "A/B/C preflight collection")
    if not path.is_file():
        raise FileNotFoundError(f"A/B/C preflight collection does not exist: {path}")
    commit = commit or _head()
    collection_hash = _require_committed(path, commit, committed_bytes)
    collection = _read_json(path)
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True):
        raise ValueError("committed A/B/C preflight collection did not pass")

    now = (now or _now()).astimezone(timezone.utc)
    created = _timestamp(collection.get("created_utc"), "preflight collection")
    age = (now - created).total_seconds()
    if age < -PREFLIGHT_FUTURE_TOLERANCE_S:
        raise ValueError("preflight collection timestamp is in the future")
    if require_fresh and age > MAX_PREFLIGHT_AGE_S:
        raise ValueError("committed A/B/C preflight must be no more than 30 minutes old")

    ports = collection.get("selected_ports")
    identities = collection.get("usb_identity_sha256_by_alias")
    receipts = collection.get("receipts")
    if (not isinstance(ports, dict) or set(ports) != set("ABC") or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            not isinstance(receipts, dict) or set(receipts) != set("ABC")):
        raise ValueError("preflight must bind ports, fingerprints, and receipts for A/B/C")
    ports = {alias: str(ports[alias]) for alias in "ABC"}
    identities = {alias: str(identities[alias]).upper() for alias in "ABC"}
    if (any(not port.strip() for port in ports.values()) or
            len({port.casefold() for port in ports.values()}) != 3):
        raise ValueError("preflight ports must be explicit and distinct")
    if (any(len(identity) != 64 or any(ch not in "0123456789ABCDEF" for ch in identity)
            for identity in identities.values()) or len(set(identities.values())) != 3):
        raise ValueError("preflight USB identities must be valid and distinct SHA-256 values")

    safe_off = collection.get("preflight_safe_off")
    if not isinstance(safe_off, dict) or set(safe_off) != set("ABC"):
        raise ValueError("preflight collection has no A/B/C safe-off map")
    for alias in "ABC":
        item = safe_off[alias]
        if (item.get("result") != "PASS" or
                item.get("radio_off_verified") is not True or
                str(item.get("usb_identity_sha256", "")).upper() != identities[alias] or
                item.get("port", "").casefold() != ports[alias].casefold()):
            raise ValueError(f"Board {alias} collection-end radio-off check failed")

    receipt_bindings: dict[str, dict[str, str]] = {}
    for alias in "ABC":
        relative = Path(str(receipts[alias]))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Board {alias} receipt path must stay beside the collection")
        child = (path.parent / relative).resolve()
        try:
            child.relative_to(ROOT.resolve())
        except ValueError as exc:
            raise ValueError(f"Board {alias} preflight receipt escapes the repository") from exc
        child_hash = _require_committed(child, commit, committed_bytes)
        child_receipt = _read_json(child)
        _profile_receipt(alias, child_receipt, ports[alias], identities[alias])
        child_created = _timestamp(child_receipt.get("created_utc"), f"Board {alias} receipt")
        child_age = (now - child_created).total_seconds()
        if child_age < -PREFLIGHT_FUTURE_TOLERANCE_S or (
                require_fresh and child_age > MAX_PREFLIGHT_AGE_S):
            raise ValueError(f"Board {alias} status receipt is outside the 30-minute freshness window")
        receipt_bindings[alias] = {
            "file": _relative(child), "sha256": child_hash,
        }
    return {
        "file": _relative(path),
        "sha256": collection_hash,
        "commit": commit,
        "created_utc": created.isoformat(),
        "age_seconds": round(age, 3),
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "board_receipts": receipt_bindings,
        "scope": "Committed status-only A/B/C identity and radio-off preflight; no capture or RF stimulus.",
    }


def validate_build_receipt(path: Path = BUILD_RECEIPT) -> tuple[dict[str, Any], dict[str, Any]]:
    """Check the receipt, source hashes, generated image/ELF, and linked-map gate."""
    receipt_path = _repo_file(path, "canary build receipt")
    if not receipt_path.is_file():
        raise FileNotFoundError("build the isolated canary and generate its receipt first")
    receipt = _read_json(receipt_path)
    if (receipt.get("schema") != "sdr8266-rawburst019canary-build-receipt/1" or
            receipt.get("result") != "PASS" or
            receipt.get("specimen") != "rawburst019canary-0.1.9-canary.1" or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("linked_map_result") != "PASS"):
        raise ValueError("RAW32 canary target build receipt did not pass")
    inputs = (
        ("source_file", "source_sha256"),
        ("platformio_file", "platformio_sha256"),
        ("host_tool_file", "host_tool_sha256"),
        ("focused_tests_file", "focused_tests_sha256"),
        ("root_focused_tests_file", "root_focused_tests_sha256"),
        ("runner_tests_file", "runner_tests_sha256"),
        ("build_receipt_tests_file", "build_receipt_tests_sha256"),
        ("runner_file", "runner_sha256"),
        ("historical_rawburst019_source_file", "historical_rawburst019_source_sha256"),
        ("map_qualifier_file", "map_qualifier_sha256"),
        ("build_receipt_tool_file", "build_receipt_tool_sha256"),
    )
    for file_key, hash_key in inputs:
        source = _repo_file(receipt.get(file_key, ""), file_key)
        if not source.is_file() or _sha256(source) != receipt.get(hash_key):
            raise ValueError(f"canary build input changed: {file_key}")
    settings = receipt.get("settings", {})
    if (settings.get("environment") != "rawburst019canary080raw32" or
            settings.get("platform") != "espressif8266@4.2.1" or
            settings.get("framework") != "framework-arduinoespressif8266 @ 3.30102.0" or
            settings.get("board") != "esp12e" or settings.get("cpu_hz") != "80000000L" or
            settings.get("serial_baud") != 115200 or settings.get("serial_format") != "8N1" or
            settings.get("transmit_path") != "NOT-PRESENT" or
            settings.get("capture_path_used_by_canary") is not False or
            settings.get("canary_upper12") != ["0x000", "0x003", "0x5AA", "0xA55", "0xFFF"]):
        raise ValueError("canary build receipt settings differ from the fixed RX-only target")
    if receipt.get("serializer_body_sha256") != receipt.get("historical_serializer_body_sha256"):
        raise ValueError("compiled source does not bind the exact historical RAW32 serializer function")

    image = _repo_file(receipt.get("image_file", ""), "canary image")
    build_image = _repo_file(receipt.get("build_output_image_file", ""),
                             "PlatformIO canary image")
    checksum = _repo_file(receipt.get("checksum_file", ""), "canary image checksum")
    elf = _repo_file(receipt.get("elf_file", ""), "canary ELF")
    map_path = _repo_file(receipt.get("linked_map_receipt_file", ""), "canary map receipt")
    if (image != (ROOT / "dist" / "rawburst019canary" /
                  "sdr8266-rx-rawburst-0.1.9-canary.1.bin").resolve() or
            checksum != (ROOT / "dist" / "rawburst019canary" /
                         "sdr8266-rx-rawburst-0.1.9-canary.1.bin.sha256").resolve() or
            receipt.get("durable_dist_artifact") is not True or
            build_image != (SPECIMEN / ".pio" / "build" /
                            "rawburst019canary080raw32" / "firmware.bin").resolve() or
            elf != (SPECIMEN / ".pio" / "build" /
                    "rawburst019canary080raw32" / "firmware.elf").resolve() or
            map_path != (SPECIMEN / "qualification-map.json").resolve()):
        raise ValueError("canary build receipt points outside the isolated target artifacts")
    if (not image.is_file() or image.stat().st_size != receipt.get("bytes") or
            _sha256(image) != receipt.get("sha256")):
        raise ValueError("durable canary firmware image differs from its build hash/length")
    expected_checksum = f"{receipt.get('sha256')}  {image.name}\n"
    if (not checksum.is_file() or _sha256(checksum) != receipt.get("checksum_file_sha256") or
            checksum.read_text(encoding="ascii") != expected_checksum):
        raise ValueError("durable canary image SHA-256 sidecar is missing or mismatched")
    if (receipt.get("build_output_image_sha256") != receipt.get("sha256") or
            receipt.get("build_output_image_bytes") != receipt.get("bytes")):
        raise ValueError("durable dist image hash/length differs from the recorded build output")
    if build_image.is_file() and (
            build_image.stat().st_size != receipt.get("build_output_image_bytes") or
            _sha256(build_image) != receipt.get("build_output_image_sha256")):
        raise ValueError("local PlatformIO output differs from the build receipt")
    if elf.is_file() and (elf.stat().st_size != receipt.get("elf_bytes") or
                          _sha256(elf) != receipt.get("elf_sha256")):
        raise ValueError("local canary ELF differs from its build hash/length")
    if not map_path.is_file() or _sha256(map_path) != receipt.get("linked_map_receipt_sha256"):
        raise ValueError("canary linked-map receipt changed")
    map_receipt = _read_json(map_path)
    checks = map_receipt.get("checks", {})
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != receipt.get("elf_sha256") or
            not checks or not all(value is True for value in checks.values())):
        raise ValueError("canary ELF failed the linked memory-map gate")
    toolchain = receipt.get("toolchain", {})
    if (toolchain.get("platform", {}).get("version") != "4.2.1" or
            toolchain.get("framework", {}).get("version") != "3.30102.0" or
            toolchain.get("xtensa_toolchain", {}).get("version") != "2.100300.220621" or
            not re_full_hash(toolchain.get("xtensa_toolchain", {}).get("compiler_sha256")) or
            not re_full_hash(toolchain.get("platform", {}).get("package_json_sha256")) or
            not re_full_hash(toolchain.get("framework", {}).get("package_json_sha256")) or
            not re_full_hash(toolchain.get("xtensa_toolchain", {}).get("package_json_sha256")) or
            not re_full_hash(receipt.get("platformio_executable_sha256")) or
            not re_full_hash(receipt.get("python_executable_sha256")) or
            not re_full_hash(receipt.get("esptool_module_sha256")) or
            "6.2.0" not in receipt.get("platformio_core", "") or
            "4.14.0" not in receipt.get("esptool_version", "")):
        raise ValueError("build receipt does not bind the pinned PlatformIO/compiler toolchain")
    artifact = {
        "image_file": receipt["image_file"],
        "image_sha256": receipt["sha256"],
        "image_bytes": receipt["bytes"],
        "receipt_file": _relative(receipt_path),
    }
    return receipt, artifact


def require_frozen_build_receipt(receipt: dict[str, Any], *,
                                 commit: str | None = None,
                                 committed_bytes: Callable[[Path, str], bytes] = _git_committed_bytes,
                                 is_ancestor: Callable[[str, str], bool] = _commit_is_ancestor
                                 ) -> None:
    """Require committed build inputs and allow later evidence-only commits."""
    expected_commit = commit or _head()
    built_from = receipt.get("built_from_commit")
    if (not isinstance(built_from, str) or len(built_from) != 40 or
            any(character not in "0123456789abcdefABCDEF" for character in built_from)):
        raise ValueError("canary build receipt has no full source commit")
    if not is_ancestor(built_from.lower(), expected_commit.lower()):
        raise ValueError("canary build source commit must be an ancestor of the preflight HEAD")
    if receipt.get("source_worktree_clean") is not True or receipt.get(
            "source_worktree_status") != "":
        raise ValueError("canary build inputs were not clean at their committed source revision")

    input_bindings = (
        ("source_file", "source_sha256"),
        ("platformio_file", "platformio_sha256"),
        ("host_tool_file", "host_tool_sha256"),
        ("focused_tests_file", "focused_tests_sha256"),
        ("root_focused_tests_file", "root_focused_tests_sha256"),
        ("runner_tests_file", "runner_tests_sha256"),
        ("build_receipt_tests_file", "build_receipt_tests_sha256"),
        ("runner_file", "runner_sha256"),
        ("historical_rawburst019_source_file", "historical_rawburst019_source_sha256"),
        ("map_qualifier_file", "map_qualifier_sha256"),
        ("build_receipt_tool_file", "build_receipt_tool_sha256"),
    )
    for file_key, hash_key in input_bindings:
        path = _repo_file(receipt.get(file_key, ""), file_key)
        current = path.read_bytes()
        if _sha256_bytes(current) != receipt.get(hash_key):
            raise ValueError(f"canary build input hash no longer matches: {file_key}")
        if current != committed_bytes(path, expected_commit):
            raise ValueError(f"canary build input is not committed at current HEAD: {file_key}")

    # The committed build receipt and linked-map gate may be committed after
    # the code revision, then remain fixed while a fresh evidence preflight
    # advances HEAD. Their source/image bindings are checked separately above.
    map_path = _repo_file(receipt.get("linked_map_receipt_file", ""),
                          "linked map receipt")
    image_path = _repo_file(receipt.get("image_file", ""), "canary image")
    checksum_path = _repo_file(receipt.get("checksum_file", ""), "canary checksum")
    for path in (BUILD_RECEIPT, map_path, image_path, checksum_path):
        if path.read_bytes() != committed_bytes(path, expected_commit):
            raise ValueError(f"canary build artifact is not committed at current HEAD: {_relative(path)}")


def re_full_hash(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64 and
            all(character in "0123456789ABCDEF" for character in value.upper()))


def validate_restore_artifact() -> dict[str, Any]:
    image = _repo_file(RESTORE_IMAGE, "RAWBURST 0.1.3 restore image")
    receipt_path = _repo_file(RESTORE_RECEIPT, "RAWBURST 0.1.3 build receipt")
    if (not image.is_file() or not receipt_path.is_file() or
            _sha256(image) != RESTORE_SHA256 or image.stat().st_size != RESTORE_BYTES or
            _sha256(receipt_path) != RESTORE_RECEIPT_SHA256):
        raise ValueError("exact RAWBURST 0.1.3 restore image/receipt changed or is missing")
    receipt = _read_json(receipt_path)
    settings = receipt.get("settings", {})
    if (receipt.get("result") != "PASS" or receipt.get("claim_class") != "TARGET-BUILD" or
            receipt.get("specimen") != "rx-rawburst-0.1.3" or
            receipt.get("sha256") != RESTORE_SHA256 or receipt.get("bytes") != RESTORE_BYTES or
            receipt.get("image_header_and_checksum") != "PASS" or
            settings.get("board_profile") != "esp12e" or settings.get("cpu_hz") != "80000000L" or
            settings.get("flash_hz") != "40000000L" or settings.get("flash_mode") != "dout"):
        raise ValueError("RAWBURST 0.1.3 restore receipt does not match the pinned image profile")
    return {
        "specimen": "rx-rawburst-0.1.3",
        "image_file": RESTORE_IMAGE.as_posix(),
        "image_sha256": RESTORE_SHA256,
        "image_bytes": RESTORE_BYTES,
        "receipt_file": RESTORE_RECEIPT.as_posix(),
        "receipt_sha256": RESTORE_RECEIPT_SHA256,
    }


def _valid_receiver_info(info: dict[str, Any], version: str, baud: int) -> bool:
    return (info.get("firmware") == "sdr8266-rawburst" and
            info.get("version") == version and
            info.get("cpu_mhz") == (160 if version == "0.1.5" else 80) and
            info.get("serial_baud", baud) == baud and
            info.get("chip") == "ESP8266EX" and info.get("flash_bytes") == 4_194_304 and
            info.get("channel") == 0 and info.get("rx_pll_offset_units") == 0 and
            info.get("map_safe") is True and info.get("radio") == "off")


def _live_receiver_status(alias: str, port: str, identity: str,
                          version: str, baud: int) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    info = identify_rawburst_port(port, baud=baud)
    validate_candidate_fingerprint(port, identity)
    if not _valid_receiver_info(info, version, baud):
        raise RuntimeError(f"Board {alias} is not centered/off RAWBURST {version}")
    return {"result": "PASS", "device_alias": f"Board {alias}", "port": port,
            "usb_identity_sha256": identity, "host_baud": baud,
            "firmware": info, "radio_off_verified": True}


def _valid_source_status(status: dict[str, Any]) -> bool:
    info = status.get("firmware", {})
    capabilities = set(str(info.get("capabilities", "")).split(","))
    return (status.get("result") == "PASS" and status.get("action") == "status" and
            status.get("radio_off_verified") is True and
            status.get("shutdown_checks_passed") is True and
            info.get("firmware") == "sdr8266-tx-fixed-2412" and
            info.get("version") == "0.1.18" and info.get("chip") == "ESP8266EX" and
            info.get("flash_bytes") == 4_194_304 and info.get("channel") == 0 and
            info.get("center_mhz") == 0 and info.get("tx_pll_offset_units") == 0 and
            info.get("radio") == "off" and info.get("tone_gate_off_readback") is True and
            info.get("tx_clock_readback") is False and info.get("wifi_off_readback") is True and
            info.get("shutdown_checks_passed") is True and "rawburst-window" in capabilities)


def _live_source_status(port: str, identity: str) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    status = operate_tx_fixture(port, "Board B", "status")
    validate_candidate_fingerprint(port, identity)
    if not _valid_source_status(status):
        raise RuntimeError("Board B status is not the stopped, radio-off TX 0.1.18 profile")
    return {**status, "port": port, "usb_identity_sha256": identity}


def _current_ports(identities: dict[str, str]) -> dict[str, str]:
    discovered = candidates()
    resolved: dict[str, str] = {}
    for alias, identity in identities.items():
        matches: list[str] = []
        for item in discovered:
            try:
                candidate_hash = hardware_id_fingerprint(item.get("hardware_id"))
            except RuntimeError:
                continue
            if candidate_hash.upper() == identity.upper():
                matches.append(str(item.get("port", "")))
        if len(matches) == 1 and matches[0]:
            resolved[alias] = matches[0]
    if len({port.casefold() for port in resolved.values()}) != len(resolved):
        return {}
    return resolved


def _canary_info(port: str, identity: str, *, turn_off: bool) -> dict[str, Any]:
    """Read canary INFO and optionally issue only the firmware's safe OFF command."""
    validate_candidate_fingerprint(port, identity)
    with rawburst_capture._connect(port, CANARY_BAUD, timeout=0.5) as ser:
        info = rawburst_capture._request_rawburst_info(ser)
        valid = (info.get("firmware") == "sdr8266-rawburst" and
                 info.get("version") == TARGET_VERSION and info.get("cpu_mhz") == 80 and
                 info.get("serial_baud") == CANARY_BAUD and
                 info.get("serial_format") == "8N1" and info.get("chip") == "ESP8266EX" and
                 info.get("flash_bytes") == 4_194_304 and info.get("map_safe") is True and
                 info.get("raw32_capable") is True and
                 info.get("raw32_encoding") == "raw32-le-u32")
        if not valid:
            raise RuntimeError("Board A is not the identity-bound RAW32 canary firmware")
        if turn_off:
            if ser.write(b"OFF\n") != 4:
                raise IOError("short canary OFF write")
            ser.flush()
            ack = rawburst_capture._read_result_line(
                ser, time.monotonic() + 2.0, (b"OFF ", b"ERR "))
            if ack.rstrip(b"\r\n") != b"OFF ok":
                raise RuntimeError("canary firmware did not acknowledge OFF")
            if ser.write(b"INFO?\n") != 6:
                raise IOError("short canary INFO? write after OFF")
            ser.flush()
            info = rawburst_capture._parse_info(rawburst_capture._read_line(
                ser, time.monotonic() + 2.0, b"INFO "))
    if (info.get("radio") != "off" or info.get("channel") != 0 or
            info.get("rx_pll_offset_units") != 0):
        raise RuntimeError("canary status did not verify centered radio-off")
    validate_candidate_fingerprint(port, identity)
    return {"result": "PASS", "firmware": info, "radio_off_verified": True,
            "off_command_sent": turn_off}


def _read_app_image(port: str, artifact: dict[str, Any],
                    identity: str) -> dict[str, Any]:
    """Read and hash A's current app-image bytes without issuing a flash write."""
    image = _repo_file(artifact.get("image_file", ""), "pinned RAWBURST 0.1.3 image")
    expected_hash = str(artifact.get("image_sha256", "")).upper()
    expected_bytes = artifact.get("image_bytes")
    if (image != _repo_file(RESTORE_IMAGE, "pinned RAWBURST 0.1.3 image") or
            expected_hash != RESTORE_SHA256 or expected_bytes != RESTORE_BYTES or
            not image.is_file() or image.stat().st_size != RESTORE_BYTES or
            _sha256(image) != RESTORE_SHA256):
        raise ValueError("pre-target readback requires the exact pinned RAWBURST 0.1.3 image")

    with tempfile.TemporaryDirectory(prefix="sdr8266-rawburst019canary-app-readback-") as directory:
        destination = Path(directory) / "board-a-app-image.bin"
        arguments = [
            "-m", "esptool", "--chip", "esp8266", "--port", port,
            "--baud", "115200", "read_flash", "0x0", f"0x{RESTORE_BYTES:X}",
            str(destination),
        ]
        command = [sys.executable, *arguments]
        validate_candidate_fingerprint(port, identity)
        try:
            result = subprocess.run(command, cwd=ROOT, capture_output=True,
                                    text=True, timeout=120)
        finally:
            validate_candidate_fingerprint(port, identity)
        if result.returncode != 0:
            raise RuntimeError(
                f"read-only Board A app-image readback failed with exit code {result.returncode}")
        if not destination.is_file():
            raise RuntimeError("read-only Board A app-image readback produced no file")
        observed_bytes = destination.stat().st_size
        observed_hash = _sha256(destination)

    matches = observed_bytes == RESTORE_BYTES and observed_hash == RESTORE_SHA256
    return {
        "result": "PASS" if matches else "FAIL",
        "operation": "read-only app-image readback",
        "read_only": True,
        "device_alias": "Board A",
        "port": port,
        "usb_identity_sha256": identity,
        "image_file": RESTORE_IMAGE.as_posix(),
        "expected_sha256": RESTORE_SHA256,
        "expected_bytes": RESTORE_BYTES,
        "readback_sha256": observed_hash,
        "readback_bytes": observed_bytes,
        "match_expected": matches,
        "command": command,
        "esptool_result": "PASS",
    }


def _safe_receiver_off(alias: str, port: str, identity: str, baud: int) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    try:
        off = emergency_rawburst_off(port, baud=baud)
        result = off.get("firmware", {})
        expected_version = "0.1.3" if alias == "A" else "0.1.5"
        if not _valid_receiver_info(result, expected_version, baud):
            raise RuntimeError(f"Board {alias} safe OFF profile/readback did not pass")
        validate_candidate_fingerprint(port, identity)
        return {**off, "result": "PASS", "port": port,
                "usb_identity_sha256": identity, "radio_off_verified": True}
    except Exception as receiver_error:
        if alias != "A":
            raise receiver_error
        canary = _canary_info(port, identity, turn_off=True)
        return {**canary, "port": port, "usb_identity_sha256": identity,
                "radio_off_verified": canary["radio_off_verified"],
                "recovery_profile": "canary firmware safe OFF"}


class TranscriptSerial:
    """Record exact host TX and target RX bytes while preserving the serial API."""

    def __init__(self, serial_port: Any, output_dir: Path):
        self.serial_port = serial_port
        self.tx_path = output_dir / "canary-host-tx.bin"
        self.rx_path = output_dir / "canary-target-rx.bin"
        self.events_path = output_dir / "canary-transcript.jsonl"
        self._tx = self.tx_path.open("xb", buffering=0)
        self._rx = self.rx_path.open("xb", buffering=0)
        self._events = self.events_path.open("xb", buffering=0)

    def _record(self, direction: str, data: bytes) -> None:
        if not data:
            return
        target = self._tx if direction == "host-tx" else self._rx
        target.write(data)
        os.fsync(target.fileno())
        event = {
            "monotonic_ns": time.monotonic_ns(),
            "direction": direction,
            "bytes": len(data),
            "sha256": _sha256_bytes(data),
            "base64": base64.b64encode(data).decode("ascii"),
        }
        self._events.write((json.dumps(event, sort_keys=True) + "\n").encode("ascii"))
        os.fsync(self._events.fileno())

    def write(self, data: bytes) -> int:
        written = self.serial_port.write(data)
        actual = data[:written]
        self._record("host-tx", actual)
        if written != len(data):
            raise IOError(f"short serial command write ({written}/{len(data)} bytes)")
        return written

    def flush(self) -> None:
        self.serial_port.flush()

    def readline(self) -> bytes:
        data = self.serial_port.readline()
        self._record("target-rx", data)
        return data

    def read(self, size: int = 1) -> bytes:
        data = self.serial_port.read(size)
        self._record("target-rx", data)
        return data

    def reset_input_buffer(self) -> None:
        reset = getattr(self.serial_port, "reset_input_buffer", None)
        if callable(reset):
            reset()
            event = {"monotonic_ns": time.monotonic_ns(),
                     "direction": "host-control", "action": "reset_input_buffer"}
            self._events.write((json.dumps(event, sort_keys=True) + "\n").encode("ascii"))
            os.fsync(self._events.fileno())

    def close(self) -> None:
        for handle in (self._tx, self._rx, self._events):
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()


def _verify_canary_files(run_dir: Path, canary: dict[str, Any]) -> dict[str, Any]:
    """Recheck the exact binary transcript, five-word frame, CRC and evidence hashes."""
    tx_path = run_dir / "canary-host-tx.bin"
    rx_path = run_dir / "canary-target-rx.bin"
    event_path = run_dir / "canary-transcript.jsonl"
    payload_path = run_dir / str(canary.get("payload_file", ""))
    for path in (tx_path, rx_path, event_path, payload_path):
        if not path.is_file():
            raise RuntimeError(f"canary evidence file is missing: {path.name}")
    try:
        payload_path.resolve().relative_to(run_dir.resolve())
    except ValueError as exc:
        raise RuntimeError("canary payload path escapes its run directory") from exc

    tx = tx_path.read_bytes()
    rx = rx_path.read_bytes()
    payload = payload_path.read_bytes()
    expected_payload = b"".join(word.to_bytes(4, "little") for word in EXPECTED_WORDS)
    if tx != b"INFO?\nCANARY\n":
        raise RuntimeError("target canary host transcript contains an unexpected command")
    if payload != expected_payload or len(payload) != 20:
        raise RuntimeError("saved canary payload differs from the fixed little-endian word pattern")

    frame_start = rx.rfind(b"RAW32DATA ")
    if frame_start < 0:
        raise RuntimeError("target transcript has no RAW32DATA framing header")
    header_end = rx.find(b"\n", frame_start)
    if header_end < 0:
        raise RuntimeError("target RAW32 header is truncated")
    header = rx[frame_start:header_end + 1]
    match = re.fullmatch(rb"RAW32DATA ([0-9]+) ([0-9A-Fa-f]{8}) ([0-9]+) ([0-9]+)\r?\n", header)
    if not match or int(match.group(1)) != 5:
        raise RuntimeError("target RAW32 header count/format does not match the five-word canary")
    header_crc = int(match.group(2), 16)
    payload_start = header_end + 1
    target_payload = rx[payload_start:payload_start + 20]
    trailer = rx[payload_start + 20:]
    end_match = re.fullmatch(
        rb"CANARYEND count=5 crc32=([0-9A-Fa-f]{8}) radio_off=1\r?\n", trailer)
    observed_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if (target_payload != payload or not end_match or
            header_crc != observed_crc or int(end_match.group(1), 16) != observed_crc or
            canary.get("crc32", "").upper() != f"{observed_crc:08X}"):
        raise RuntimeError("target count/CRC framing or exact payload failed replay verification")

    event_tx = bytearray()
    event_rx = bytearray()
    for line in event_path.read_text(encoding="ascii").splitlines():
        event = json.loads(line)
        direction = event.get("direction")
        if direction not in {"host-tx", "target-rx"}:
            continue
        raw = base64.b64decode(event.get("base64", ""), validate=True)
        if (len(raw) != event.get("bytes") or
                _sha256_bytes(raw) != event.get("sha256")):
            raise RuntimeError("canary event transcript contains an invalid byte record")
        (event_tx if direction == "host-tx" else event_rx).extend(raw)
    if bytes(event_tx) != tx or bytes(event_rx) != rx:
        raise RuntimeError("JSONL event transcript differs from the exact TX/RX byte streams")

    return {
        "count": 5,
        "crc32": f"{observed_crc:08X}",
        "payload_bytes": len(payload),
        "payload_file": payload_path.name,
        "hashes": {
            "payload_sha256": _sha256(payload_path),
            "host_tx_sha256": _sha256(tx_path),
            "target_rx_sha256": _sha256(rx_path),
            "transcript_sha256": _sha256(event_path),
        },
        "host_commands": ["INFO?", "CANARY"],
    }


def _open_canary_serial(serial_module: Any, port: str) -> Any:
    """Open A's UART with reset/boot-strap lines inactive from the first edge."""
    serial_port = serial_module.Serial(
        port=None, baudrate=CANARY_BAUD, timeout=0.25, write_timeout=2.0,
        rtscts=False, dsrdtr=False,
    )
    # pyserial otherwise defaults both control lines to asserted. On this
    # ESP8266 USB-UART wiring that can reset the target as the port opens.
    # Configure them while closed so SetCommState sees the inactive levels.
    serial_port.dtr = False
    serial_port.rts = False
    serial_port.port = port
    serial_port.open()
    return serial_port


def _run_live_canary(port: str, identity: str, output_dir: Path,
                     timeout_s: float = 8.0) -> dict[str, Any]:
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pyserial is required to run the explicit target canary") from exc
    validate_candidate_fingerprint(port, identity)
    with _open_canary_serial(serial, port) as serial_port:
        recorder = TranscriptSerial(serial_port, output_dir)
        try:
            result = run_canary(recorder, timeout_s=timeout_s)
        finally:
            recorder.close()
    payload = bytes.fromhex(result.get("payload_hex", ""))
    expected = b"".join(word.to_bytes(4, "little") for word in EXPECTED_WORDS)
    if payload != expected or len(payload) != 20:
        raise CanaryError("validated target canary payload does not match the fixed 20-byte vector")
    payload_path = output_dir / "canary-payload.raw32"
    with payload_path.open("xb", buffering=0) as handle:
        handle.write(payload)
        os.fsync(handle.fileno())
    validate_candidate_fingerprint(port, identity)
    tx_path = output_dir / "canary-host-tx.bin"
    rx_path = output_dir / "canary-target-rx.bin"
    events_path = output_dir / "canary-transcript.jsonl"
    tx_bytes = tx_path.read_bytes()
    if tx_bytes != b"INFO?\nCANARY\n":
        raise CanaryError("target canary host transcript contains an unexpected command")
    result_without_payload = {key: value for key, value in result.items()
                              if key != "payload_hex"}
    result_without_payload["payload_file"] = payload_path.name
    result_without_payload["payload_bytes"] = len(payload)
    result_without_payload["hashes"] = {
        "payload_sha256": _sha256(payload_path),
        "host_tx_sha256": _sha256(tx_path),
        "target_rx_sha256": _sha256(rx_path),
        "transcript_sha256": _sha256(events_path),
    }
    result_without_payload["host_commands"] = ["INFO?", "CANARY"]
    result_without_payload["capture_started"] = False
    result_without_payload["tx_started"] = False
    result_without_payload["rf_stimulus_used"] = False
    return result_without_payload


@dataclass
class HardwareOps:
    validate_fingerprint: Callable[[str, str], None] = validate_candidate_fingerprint
    receiver_status: Callable[[str, str, str, str, int], dict[str, Any]] = _live_receiver_status
    source_status: Callable[[str, str], dict[str, Any]] = _live_source_status
    read_app_image: Callable[[str, dict[str, Any], str], dict[str, Any]] = _read_app_image
    install_image: Callable[[str, dict[str, Any], str], dict[str, Any]] = _install_image
    run_canary: Callable[[str, str, Path, float], dict[str, Any]] = _run_live_canary
    safe_receiver_off: Callable[[str, str, str, int], dict[str, Any]] = _safe_receiver_off
    resolve_ports: Callable[[dict[str, str]], dict[str, str]] = _current_ports


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="\n", dir=path.parent,
                prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = handle.name
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            try:
                Path(temporary).unlink()
            except OSError:
                pass


def _exclusive_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _check_output_dir(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    try:
        resolved.relative_to((SPECIMEN / "runs").resolve())
    except ValueError as exc:
        raise ValueError("canary run output must stay under specimens/rawburst019canary/runs") from exc
    if resolved.exists():
        raise FileExistsError(f"refusing to overwrite existing canary run: {resolved}")
    resolved.mkdir(parents=True)
    return resolved


def _consume_preflight(binding: dict[str, Any], run_dir: Path) -> Path:
    marker_dir = SPECIMEN / "runs" / "consumed-preflights"
    marker = marker_dir / f"{binding['sha256']}.json"
    _exclusive_json(marker, {
        "schema": "sdr8266-rawburst019canary-preflight-consumption/1",
        "preflight_file": binding["file"],
        "preflight_sha256": binding["sha256"],
        "preflight_commit": binding["commit"],
        "run_directory": _relative(run_dir),
        "consumed_utc": _now().isoformat(),
        "one_shot": True,
    })
    return marker


def _assert_restore_flash(flash: dict[str, Any], artifact: dict[str, Any]) -> None:
    if (flash.get("write_verify") != "PASS" or
            flash.get("readback_sha256_check") != "PASS" or
            flash.get("readback_bytes") != artifact["image_bytes"] or
            flash.get("readback_sha256", "").upper() != artifact["image_sha256"].upper()):
        raise RuntimeError("app-image write/readback did not match the exact restore image")


def _assert_pre_target_image(check: dict[str, Any], port: str,
                             identity: str, artifact: dict[str, Any]) -> None:
    command = check.get("command")
    expected_prefix = [
        sys.executable, "-m", "esptool", "--chip", "esp8266", "--port", port,
        "--baud", "115200", "read_flash", "0x0", f"0x{RESTORE_BYTES:X}",
    ]
    if (check.get("result") != "PASS" or
            check.get("operation") != "read-only app-image readback" or
            check.get("read_only") is not True or
            check.get("device_alias") != "Board A" or check.get("port") != port or
            check.get("usb_identity_sha256", "").upper() != identity.upper() or
            check.get("image_file") != artifact.get("image_file") or
            check.get("expected_sha256", "").upper() != RESTORE_SHA256 or
            check.get("expected_bytes") != RESTORE_BYTES or
            check.get("readback_sha256", "").upper() != RESTORE_SHA256 or
            check.get("readback_bytes") != RESTORE_BYTES or
            check.get("match_expected") is not True or
            check.get("esptool_result") != "PASS" or
            not isinstance(command, list) or command[:len(expected_prefix)] != expected_prefix or
            len(command) != len(expected_prefix) + 1 or
            Path(str(command[-1])).name != "board-a-app-image.bin" or
            "write_flash" in command):
        raise RuntimeError("Board A pre-target app-image readback differs from pinned RAWBURST 0.1.3")


def _restore_board_a(state: dict[str, Any], run_dir: Path,
                     preflight: dict[str, Any], restore_artifact: dict[str, Any],
                     ops: HardwareOps) -> None:
    identities = preflight["usb_identity_sha256_by_alias"]
    state["phase"] = "RESTORE-A"
    state["restore_required"] = True
    state["restore_attempts"] = int(state.get("restore_attempts", 0)) + 1
    state["restore_attempt_started_utc"] = _now().isoformat()
    _atomic_json(run_dir / "run-state.json", state)
    ports = ops.resolve_ports(identities)
    port_a = ports.get("A")
    if not port_a:
        raise RuntimeError("Board A identity could not be uniquely resolved for restoration")
    ops.validate_fingerprint(port_a, identities["A"])
    flash = ops.install_image(port_a, restore_artifact, identities["A"])
    _assert_restore_flash(flash, restore_artifact)
    status = ops.receiver_status("A", port_a, identities["A"], "0.1.3", 115200)
    info = status.get("firmware", {})
    if (status.get("result") != "PASS" or status.get("radio_off_verified") is not True or
            status.get("usb_identity_sha256", "").upper() != identities["A"] or
            not _valid_receiver_info(info, "0.1.3", 115200)):
        raise RuntimeError("Board A exact RAWBURST 0.1.3 profile/off verification failed")
    state["restore_flash"] = flash
    state["restored_profile_status"] = status
    state["restore_verified"] = True
    state["restore_required"] = False
    state["restore_completed_utc"] = _now().isoformat()
    _atomic_json(run_dir / "run-state.json", state)


def _final_radio_off(preflight: dict[str, Any], ops: HardwareOps) -> dict[str, Any]:
    ports = ops.resolve_ports(preflight["usb_identity_sha256_by_alias"])
    identities = preflight["usb_identity_sha256_by_alias"]
    baud = {"A": 115200, "C": 460800}
    final: dict[str, Any] = {}
    for alias in "ABC":
        port = ports.get(alias)
        if not port:
            final[alias] = {"result": "FAIL", "radio_off_verified": False,
                            "failure": "board identity was not uniquely resolved"}
            continue
        try:
            ops.validate_fingerprint(port, identities[alias])
            if alias == "B":
                status = ops.source_status(port, identities[alias])
                passed = _valid_source_status(status)
            else:
                status = ops.safe_receiver_off(alias, port, identities[alias], baud[alias])
                info = status.get("firmware", {})
                expected = "0.1.3" if alias == "A" else "0.1.5"
                passed = (status.get("radio_off_verified") is True and
                          info.get("radio") == "off" and
                          (info.get("version") == expected or
                           (alias == "A" and info.get("version") == TARGET_VERSION)))
            final[alias] = {
                "result": "PASS" if passed else "FAIL",
                "device_alias": f"Board {alias}", "port": port,
                "usb_identity_sha256": identities[alias],
                "status": status,
                "radio_off_verified": passed,
            }
        except BaseException as exc:
            final[alias] = {
                "result": "FAIL", "device_alias": f"Board {alias}", "port": port,
                "usb_identity_sha256": identities[alias], "radio_off_verified": False,
                "failure": {"type": type(exc).__name__, "message": str(exc)},
            }
    final["all_devices_radio_off_verified"] = all(
        final.get(alias, {}).get("result") == "PASS" and
        final.get(alias, {}).get("radio_off_verified") is True for alias in "ABC")
    return final


def execute_one_shot(preflight: dict[str, Any], target: dict[str, Any],
                     restore_artifact: dict[str, Any], output_dir: Path,
                     ops: HardwareOps | None = None) -> dict[str, Any]:
    """Execute one explicit synthetic stream; always restore after a flash attempt."""
    ops = ops or HardwareOps()
    run_dir = output_dir.resolve()
    identities = preflight["usb_identity_sha256_by_alias"]
    ports = preflight["ports"]
    state: dict[str, Any] = {
        "schema": SCHEMA,
        "mission": "SDR8266-RX-001",
        "result": "RUNNING",
        "phase": "PRE-INSTALL-IDENTITY-STATUS",
        "created_utc": _now().isoformat(),
        "preflight": preflight,
        "target_build_receipt_file": _relative(BUILD_RECEIPT),
        "target_build_receipt_sha256": _sha256(BUILD_RECEIPT),
        "target_image_file": target["image_file"],
        "target_image_sha256": target["image_sha256"],
        "restore_artifact": restore_artifact,
        "pre_target_app_image_check": {
            "result": "NOT-RUN",
            "operation": "read-only app-image readback",
            "read_only": True,
            "device_alias": "Board A",
            "port": ports["A"],
            "usb_identity_sha256": identities["A"],
            "image_file": restore_artifact["image_file"],
            "expected_sha256": RESTORE_SHA256,
            "expected_bytes": RESTORE_BYTES,
            "command_template": [
                sys.executable, "-m", "esptool", "--chip", "esp8266", "--port",
                ports["A"], "--baud", "115200", "read_flash", "0x0",
                f"0x{RESTORE_BYTES:X}", "<temporary-readback-file>",
            ],
        },
        "install_attempted": False,
        "restore_required": False,
        "restore_verified": False,
        "restore_attempts": 0,
        "capture_started": False,
        "capture_command_sent": False,
        "rf_stimulus_used": False,
        "tx_started": False,
        "tx_command_sent": False,
        "failure": None,
        "pre_install_status": {},
        "canary": None,
        "final_radio_off": {},
        "forbidden_commands_sent": [],
        "scope": (
            "Board A-only explicit synthetic CANARY through the compiled RAW32 serializer; "
            "no receiver INIT/CAPTURE, source TX, RF stimulus, or sample-field semantics claim."
        ),
    }
    state_path = run_dir / "run-state.json"
    _atomic_json(state_path, state)
    preflight_marker: Path | None = None
    first_failure: BaseException | None = None
    try:
        for alias in "ABC":
            ops.validate_fingerprint(ports[alias], identities[alias])
        state["identity_mapping_verified"] = True
        for alias in "ABC":
            if alias == "B":
                status = ops.source_status(ports[alias], identities[alias])
                passed = _valid_source_status(status)
            else:
                version, baud = (("0.1.3", 115200) if alias == "A"
                                 else ("0.1.5", 460800))
                status = ops.receiver_status(
                    alias, ports[alias], identities[alias], version, baud)
                info = status.get("firmware", {})
                passed = (status.get("result") == "PASS" and
                          status.get("radio_off_verified") is True and
                          status.get("usb_identity_sha256", "").upper() == identities[alias] and
                          _valid_receiver_info(info, version, baud))
            state["pre_install_status"][alias] = status
            if not passed:
                raise RuntimeError(f"Board {alias} did not pass its pre-install radio-off profile")
            _atomic_json(state_path, state)

        state["phase"] = "READ-ONLY-PRE-TARGET-IMAGE-CHECK"
        image_check = state["pre_target_app_image_check"]
        image_check["result"] = "PENDING"
        image_check["started_utc"] = _now().isoformat()
        _atomic_json(state_path, state)
        try:
            readback = ops.read_app_image(ports["A"], restore_artifact, identities["A"])
        except BaseException as readback_error:
            image_check["result"] = "FAIL"
            image_check["failure"] = {
                "type": type(readback_error).__name__,
                "message": str(readback_error),
            }
            image_check["finished_utc"] = _now().isoformat()
            _atomic_json(state_path, state)
            raise
        image_check.update(readback)
        image_check["finished_utc"] = _now().isoformat()
        _atomic_json(state_path, state)
        _assert_pre_target_image(image_check, ports["A"], identities["A"], restore_artifact)

        preflight_marker = _consume_preflight(preflight, run_dir)
        state["preflight_consumption_file"] = _relative(preflight_marker)
        state["preflight_consumed"] = True
        state["phase"] = "INSTALL-BOARD-A"
        state["install_attempted"] = True
        state["restore_required"] = True
        state["install_started_utc"] = _now().isoformat()
        # Durable restore obligation precedes any bootloader/write command.
        _atomic_json(state_path, state)
        flash = ops.install_image(ports["A"], target, identities["A"])
        if (flash.get("write_verify") != "PASS" or
                flash.get("readback_sha256_check") != "PASS" or
                flash.get("readback_bytes") != target.get("image_bytes") or
                flash.get("readback_sha256", "").upper() != target["image_sha256"].upper()):
            raise RuntimeError("canary image write/readback did not match the frozen build")
        state["install_flash"] = flash
        refreshed_ports = ops.resolve_ports(identities)
        if not refreshed_ports.get("A"):
            raise RuntimeError("Board A identity could not be uniquely resolved after target flash")
        ports["A"] = refreshed_ports["A"]
        state["ports_after_install"] = dict(ports)
        state["phase"] = "CANARY-TRANSPORT"
        state["canary_started_utc"] = _now().isoformat()
        _atomic_json(state_path, state)

        canary = ops.run_canary(ports["A"], identities["A"], run_dir, 8.0)
        if (canary.get("result") != "PASS" or canary.get("count") != 5 or
                canary.get("radio_off") is not True or
                canary.get("transport_qualified") is not True or
                canary.get("physical_sample_field_semantics") != "not qualified" or
                canary.get("capture_started") is not False or
                canary.get("tx_started") is not False or
                canary.get("rf_stimulus_used") is not False):
            raise RuntimeError("target CANARY did not pass its fixed transport/off gate")
        if canary.get("host_commands") != ["INFO?", "CANARY"]:
            raise RuntimeError("target CANARY host transcript contains an unexpected command")
        state["canary"] = {**canary, **_verify_canary_files(run_dir, canary)}
        state["canary_completed_utc"] = _now().isoformat()
        _atomic_json(state_path, state)
    except BaseException as exc:
        first_failure = exc
        state["failure"] = {"type": type(exc).__name__, "message": str(exc)}
        partial_hashes: dict[str, str] = {}
        for name, filename in (
                ("host_tx_sha256", "canary-host-tx.bin"),
                ("target_rx_sha256", "canary-target-rx.bin"),
                ("transcript_sha256", "canary-transcript.jsonl"),
                ("payload_sha256", "canary-payload.raw32")):
            candidate = run_dir / filename
            if candidate.is_file():
                partial_hashes[name] = _sha256(candidate)
        if partial_hashes:
            state["partial_canary_hashes"] = partial_hashes
        try:
            _atomic_json(state_path, state)
        except BaseException as checkpoint_error:
            state["checkpoint_write_failure"] = {
                "type": type(checkpoint_error).__name__,
                "message": str(checkpoint_error),
            }
    finally:
        if state.get("restore_required") is True:
            try:
                _restore_board_a(state, run_dir, preflight, restore_artifact, ops)
            except BaseException as restore_error:
                state["restore_verified"] = False
                state["restore_required"] = True
                state["restore_failure"] = {
                    "type": type(restore_error).__name__,
                    "message": str(restore_error),
                }
                if state.get("failure") is None:
                    state["failure"] = dict(state["restore_failure"])
                try:
                    _atomic_json(state_path, state)
                except BaseException:
                    pass
        try:
            state["phase"] = "FINAL-A-B-C-RADIO-OFF"
            state["final_radio_off"] = _final_radio_off(preflight, ops)
        except BaseException as final_error:
            state["final_radio_off"] = {
                "all_devices_radio_off_verified": False,
                "failure": {"type": type(final_error).__name__, "message": str(final_error)},
            }
        state["all_devices_radio_off_verified"] = (
            state.get("final_radio_off", {}).get("all_devices_radio_off_verified") is True)
        state["phase"] = "COMPLETE" if not state.get("restore_required") else "RESTORE-REQUIRED"
        state["finished_utc"] = _now().isoformat()
        state["result"] = (
            "PASS" if first_failure is None and state.get("canary", {}).get("result") == "PASS" and
            state.get("restore_verified") is True and
            state.get("all_devices_radio_off_verified") is True and
            state.get("failure") is None else "FAIL")
        try:
            _atomic_json(state_path, state)
        except BaseException as final_write_error:
            state["result"] = "FAIL"
            state["checkpoint_write_failure"] = {
                "type": type(final_write_error).__name__,
                "message": str(final_write_error),
            }
    return state


def run(preflight_collection: Path, output_dir: Path, *,
        operator_confirmation: str, now: datetime | None = None,
        ops: HardwareOps | None = None,
        committed_bytes: Callable[[Path, str], bytes] = _git_committed_bytes) -> dict[str, Any]:
    if operator_confirmation != CONFIRMATION:
        raise PermissionError(f"physical canary requires --operator-confirmation {CONFIRMATION}")
    preflight = validate_preflight(preflight_collection, now=now,
                                   committed_bytes=committed_bytes)
    build, target = validate_build_receipt()
    require_frozen_build_receipt(build)
    restore_artifact = validate_restore_artifact()
    output = _check_output_dir(output_dir)
    return execute_one_shot(preflight, target, restore_artifact, output, ops)


def restore_only(run_directory: Path, *, ops: HardwareOps | None = None,
                 committed_bytes: Callable[[Path, str], bytes] = _git_committed_bytes
                 ) -> dict[str, Any]:
    """Resume only exact Board A restoration from a persisted partial-run receipt."""
    ops = ops or HardwareOps()
    run_dir = _repo_file(run_directory, "canary recovery directory")
    try:
        run_dir.relative_to((SPECIMEN / "runs").resolve())
    except ValueError as exc:
        raise ValueError("recovery directory must stay under specimens/rawburst019canary/runs") from exc
    state_path = run_dir / "run-state.json"
    if not state_path.is_file():
        raise FileNotFoundError("canary recovery checkpoint is missing")
    state = _read_json(state_path)
    if (state.get("schema") != SCHEMA or state.get("result") == "PASS" or
            state.get("install_attempted") is not True):
        raise ValueError("recovery requires an incomplete/failed run with a target flash attempt")
    preflight_ref = state.get("preflight", {})
    preflight_path = _repo_file(preflight_ref.get("file", ""), "recovery preflight")
    preflight = validate_preflight(
        preflight_path, commit=preflight_ref.get("commit"), require_fresh=False,
        committed_bytes=committed_bytes)
    if preflight.get("sha256") != preflight_ref.get("sha256"):
        raise ValueError("recovery checkpoint no longer binds the same committed A/B/C preflight")
    restore_artifact = validate_restore_artifact()
    if state.get("restore_required") is True:
        try:
            _restore_board_a(state, run_dir, preflight, restore_artifact, ops)
        except BaseException as exc:
            state["restore_verified"] = False
            state["restore_required"] = True
            state["restore_failure"] = {"type": type(exc).__name__, "message": str(exc)}
            try:
                _atomic_json(state_path, state)
            except BaseException:
                pass
    state["phase"] = "RECOVERY-FINAL-RADIO-OFF"
    try:
        state["final_radio_off"] = _final_radio_off(preflight, ops)
    except BaseException as exc:
        state["final_radio_off"] = {
            "all_devices_radio_off_verified": False,
            "failure": {"type": type(exc).__name__, "message": str(exc)},
        }
    state["all_devices_radio_off_verified"] = (
        state.get("final_radio_off", {}).get("all_devices_radio_off_verified") is True)
    state["recovery_finished_utc"] = _now().isoformat()
    state["recovery_result"] = (
        "PASS" if state.get("restore_verified") is True and
        state.get("restore_required") is False and
        state.get("all_devices_radio_off_verified") is True else "FAIL")
    if state["recovery_result"] == "PASS" and (state.get("canary") or {}).get("result") == "PASS":
        state["result"] = "PASS"
        state["phase"] = "COMPLETE"
    else:
        state["result"] = "FAIL"
        state["phase"] = "RECOVERY-COMPLETE-OR-FAILED"
    _atomic_json(state_path, state)
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-collection", type=Path)
    mode.add_argument("--restore-only", type=Path, help="run directory with a partial-run checkpoint")
    parser.add_argument("--output-dir", type=Path,
                        help="new directory under specimens/rawburst019canary/runs")
    parser.add_argument("--operator-confirmation")
    args = parser.parse_args(argv)
    try:
        if args.restore_only:
            result = restore_only(args.restore_only)
        else:
            if args.output_dir is None:
                parser.error("--output-dir is required with --preflight-collection")
            result = run(args.preflight_collection, args.output_dir,
                         operator_confirmation=args.operator_confirmation or "")
    except (OSError, ValueError, PermissionError, RuntimeError, CanaryError,
            subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    summary = {
        "result": result.get("result"),
        "phase": result.get("phase"),
        "run_directory": str((args.restore_only if args.restore_only else args.output_dir).resolve()),
        "canary": result.get("canary"),
        "restore_verified": result.get("restore_verified"),
        "restore_required": result.get("restore_required"),
        "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
        "capture_started": False,
        "tx_started": False,
        "rf_stimulus_used": False,
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
