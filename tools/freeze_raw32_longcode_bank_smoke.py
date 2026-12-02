#!/usr/bin/env python3
"""Freeze an immutable, source-off 100 ms long-code bank smoke plan for Board C."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "sdr8266-raw32-longcode-bank-smoke-preregistration/1"
MAX_PREFLIGHT_AGE = timedelta(minutes=30)
FUTURE_CLOCK_TOLERANCE = timedelta(seconds=5)

BANK_BUILD_RECEIPT = Path("evidence/build/rawburst-bank-runtime-0.1.2-20261202.json")
BANK_MAP_RECEIPT = Path("evidence/build/rawburst-bank-runtime-0.1.2-map-20261202.json")
RESTORE_IMAGE = Path("dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin")
RESTORE_RECEIPT = Path("evidence/build/rx-rawburst-460800-0.1.5.json")
SOURCE_OFF_IMAGE = Path("dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin")
SOURCE_OFF_RECEIPT = Path("evidence/build/tx-fixed-2412-0.1.18.json")

IMPLEMENTATION_FILES = (
    "specimens/rawburst019longcodebankruntime/platformio.ini",
    "specimens/rawburst019longcodebankruntime/src/main.cpp",
    "tools/build_rawburst_longcode_bank.py",
    "tools/qualify_rawburst_bank_runtime.py",
    "tools/build_rawburst_bank_runtime.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_longcode_bank.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "tools/freeze_raw32_bank_smoke.py",
    "tools/freeze_raw32_longcode_bank_smoke.py",
    "tools/run_raw32_longcode_bank_smoke.py",
)


def _repo_path(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must remain inside the repository") from exc
    return resolved


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _source_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest().upper()


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON receipt must contain an object: {path}")
    return value


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _write_new_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(path, flags, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def _created_utc(receipt: dict[str, Any], label: str) -> datetime:
    value = receipt.get("created_utc")
    if not isinstance(value, str):
        raise ValueError(f"{label} has no created_utc timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} created_utc is invalid") from exc
    if result.tzinfo is None:
        raise ValueError(f"{label} created_utc must include a timezone")
    return result.astimezone(timezone.utc)


def _require_identity(value: Any, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9A-Fa-f]{64}", value):
        raise ValueError(f"{label} is not a SHA-256 USB identity fingerprint")
    return value.upper()


def _validate_preflight(preflight_dir: Path, now: datetime
                        ) -> tuple[dict[str, Any], dict[str, Any], dict[str, str], dict[str, str]]:
    preflight_dir = _repo_path(preflight_dir, "preflight directory")
    collection_path = preflight_dir / "collection.json"
    collection = _read_json(collection_path)
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("failures") not in ({}, None) or
            collection.get("safe_off_failures") not in ({}, None)):
        raise ValueError("fresh preflight collection is not an all-board safe-off PASS")
    collection_created = _created_utc(collection, "preflight collection")
    age = now - collection_created
    if age < -FUTURE_CLOCK_TOLERANCE or age > MAX_PREFLIGHT_AGE:
        raise ValueError("status-only preflight must be no more than 30 minutes old")

    ports_value = collection.get("selected_ports")
    identities_value = collection.get("usb_identity_sha256_by_alias")
    if not isinstance(ports_value, dict) or set(ports_value) != set("ABC"):
        raise ValueError("preflight must bind current ports for Boards A, B and C")
    if not isinstance(identities_value, dict) or set(identities_value) != set("ABC"):
        raise ValueError("preflight must bind USB identities for Boards A, B and C")
    ports = {alias: str(ports_value[alias]) for alias in "ABC"}
    identities = {alias: _require_identity(identities_value[alias], f"Board {alias} identity")
                  for alias in "ABC"}
    if (any(not port for port in ports.values()) or
            len({port.casefold() for port in ports.values()}) != 3 or
            len(set(identities.values())) != 3):
        raise ValueError("preflight ports and USB identities must be distinct")

    receipt_paths: dict[str, Path] = {}
    receipts: dict[str, Any] = {}
    for alias in "ABC":
        path = preflight_dir / f"board-{alias.lower()}.json"
        receipt = _read_json(path)
        receipt_created = _created_utc(receipt, f"Board {alias} preflight")
        receipt_age = now - receipt_created
        if (receipt_age < -FUTURE_CLOCK_TOLERANCE or receipt_age > MAX_PREFLIGHT_AGE or
                receipt_created > collection_created + FUTURE_CLOCK_TOLERANCE):
            raise ValueError(f"Board {alias} preflight timestamp is stale or postdates its collection")
        if (receipt.get("result") != "PASS" or
                receipt.get("claim_class") != "PHYSICAL-STATUS-ONLY" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != ports[alias] or
                _require_identity(receipt.get("usb_identity_sha256"),
                                  f"Board {alias} receipt identity") != identities[alias] or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                receipt.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} receipt is not bound status-only safe-off evidence")
        info = _require_object(receipt.get("firmware"), f"Board {alias} firmware profile")
        host_serial = _require_object(receipt.get("host_serial"), f"Board {alias} serial profile")
        safe_off = _require_object(receipt.get("preflight_safe_off"),
                                   f"Board {alias} final safe-off receipt")
        expected = {
            "A": ("sdr8266-rawburst", "0.1.3", 80, 115200),
            "C": ("sdr8266-rawburst", "0.1.5", 160, 460800),
        }
        if alias in expected:
            firmware, version, cpu, baud = expected[alias]
            if (info.get("firmware") != firmware or info.get("version") != version or
                    info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
                    info.get("cpu_mhz") != cpu or info.get("channel") != 0 or
                    info.get("rx_pll_offset_units") != 0 or info.get("map_safe") is not True or
                    info.get("radio") != "off" or host_serial.get("baud") != baud):
                raise ValueError(f"Board {alias} is not at its expected centered/off restore profile")
            final_status = _require_object(safe_off.get("status"),
                                            f"Board {alias} final safe-off status")
            final_firmware = _require_object(final_status.get("firmware"),
                                             f"Board {alias} final safe-off firmware")
            if (safe_off.get("result") != "PASS" or
                    safe_off.get("radio_off_verified") is not True or
                    final_status.get("centered") is not True or
                    final_status.get("radio_off_verified") is not True or
                    final_firmware.get("radio") != "off"):
                raise ValueError(
                    f"Board {alias} has no final centered, radio-off status in preflight")
        else:
            if (receipt.get("action") != "status" or
                    info.get("firmware") != "sdr8266-tx-fixed-2412" or
                    info.get("version") != "0.1.18" or info.get("chip") != "ESP8266EX" or
                    info.get("flash_bytes") != 4_194_304 or info.get("cpu_mhz") != 80 or
                    info.get("channel") != 0 or info.get("tx_pll_offset_units") != 0 or
                    info.get("center_mhz") != 0 or info.get("radio") != "off" or
                    info.get("tone_gate_off_readback") is not True or
                    info.get("tx_clock_readback") is not False or
                    info.get("wifi_off_readback") is not True or
                    info.get("shutdown_checks_passed") is not True or
                    receipt.get("radio_off_verified") is not True or
                    safe_off.get("result") != "PASS" or
                    safe_off.get("radio_off_verified") is not True):
                raise ValueError("Board B source is not verified stopped and radio-off")
            final_status = _require_object(safe_off.get("status"),
                                            "Board B final ESTOP safe-off status")
            final_firmware = _require_object(final_status.get("firmware"),
                                             "Board B final ESTOP firmware status")
            if (final_status.get("action") != "estop" or
                    final_status.get("shutdown_checks_passed") is not True or
                    final_status.get("radio_off_verified") is not True or
                    final_firmware.get("radio") != "off"):
                raise ValueError(
                    "Board B final ESTOP status does not pass shutdown and radio-off checks")
        receipt_paths[alias] = path
        receipts[alias] = receipt

    if collection.get("receipts") != {alias: f"board-{alias.lower()}.json" for alias in "ABC"}:
        raise ValueError("preflight collection receipt map differs from the frozen A/B/C files")
    file_bindings = {
        "collection": {"file": _relative(collection_path), "sha256": _sha256(collection_path)},
        "boards": {
            alias: {"file": _relative(receipt_paths[alias]), "sha256": _sha256(receipt_paths[alias])}
            for alias in "ABC"
        },
    }
    return collection, file_bindings, ports, identities


def _validate_artifacts() -> dict[str, Any]:
    build_path = _repo_path(ROOT / BANK_BUILD_RECEIPT, "bank build receipt")
    build = _read_json(build_path)
    settings = _require_object(build.get("settings"), "BANK32 build settings")
    if (build.get("schema") != "sdr8266-rawburst-longcode-bank-build/1" or
            build.get("result") != "PASS" or build.get("claim_class") != "TARGET-BUILD" or
            build.get("image_header_and_checksum") != "PASS" or
            build.get("map_result") != "PASS" or
            build.get("specimen") != "rawburst-bank-runtime-0.1.2" or
            settings.get("reported_version") != "BANK32-0.1.2" or
            settings.get("bank_rows") != 32 or
            settings.get("samples_per_row") != 64 or
            settings.get("cpu_hz") != "80000000L" or
            settings.get("serial_baud") != "115200" or
            settings.get("metadata_bytes") != 640 or
            settings.get("first_row_us") != 1000 or
            settings.get("row_period_us") != 100000 or
            settings.get("raw32_bank_time_sync") is not True or
            settings.get("raw32_bank_longcode_profile") is not True or
            settings.get("transmit_path") != "NOT-PRESENT" or
            build.get("runtime_heap") != "NOT-RUN; fresh target INFO and cadence smoke required" or
            build.get("target_execution") != "NOT-RUN" or
            build.get("physical_execution") != "NOT-RUN"):
        raise ValueError("bank build receipt does not prove the exact compile-only BANK32-0.1.2 profile")

    image = _repo_path(ROOT / str(build.get("artifact_file", "")), "bank image")
    if (not image.is_file() or image.stat().st_size != build.get("artifact_bytes") or
            _sha256(image) != build.get("artifact_sha256")):
        raise ValueError("long-code bank image file/size/hash does not match its build receipt")
    checksums_path = _repo_path(ROOT / str(build.get("artifact_checksums_file", "")),
                                "bank checksum list")
    if not checksums_path.is_file() or _sha256(checksums_path) != build.get("artifact_checksums_sha256"):
        raise ValueError("long-code bank checksum-list hash does not match its build receipt")

    map_path = _repo_path(ROOT / str(build.get("map_receipt_file", "")), "bank map receipt")
    if (map_path != _repo_path(ROOT / BANK_MAP_RECEIPT, "expected bank map receipt") or
            not map_path.is_file() or _sha256(map_path) != build.get("map_receipt_sha256")):
        raise ValueError("BANK32 map receipt file/hash does not match the build receipt")
    map_receipt = _read_json(map_path)
    geometry_validation = _require_object(map_receipt.get("geometry_validation"),
                                         "BANK32 map geometry validation")
    if (map_receipt.get("schema") != "sdr8266-rawburst-bank-runtime-map/1" or
            map_receipt.get("result") != "PASS" or
            map_receipt.get("physical_execution") != "NOT-RUN" or
            map_receipt.get("target_execution") != "NOT-RUN" or
            map_receipt.get("elf_sha256") != build.get("target_elf_sha256") or
            geometry_validation.get("metadata_bytes") != 640 or
            geometry_validation.get("result") != "PASS"):
        raise ValueError("BANK32 map receipt is not a passing exact 640-byte-metadata target map")

    source_checks = (
        ("specimens/rawburst019longcodebankruntime/src/main.cpp", "source_sha256_normalized_lf"),
        ("specimens/rawburst019longcodebankruntime/platformio.ini", "platformio_sha256_normalized_lf"),
        ("tools/build_rawburst_longcode_bank.py", "build_tool_sha256"),
    )
    build_source_hashes: dict[str, str] = {}
    for relative, receipt_key in source_checks:
        source = _repo_path(ROOT / relative, "long-code bank implementation source")
        expected = build.get(receipt_key)
        actual = _source_sha256(source) if relative.endswith((".cpp", ".ini")) else _sha256(source)
        if not isinstance(expected, str) or actual != expected:
            raise ValueError(f"long-code bank build receipt source hash mismatch: {relative}")
        build_source_hashes[relative] = actual

    pins = _require_object(build.get("pinned_tx021_source_hashes"),
                           "BANK32 immutable TX021 build pins")
    for relative, expected in pins.items():
        source = _repo_path(ROOT / relative, "pinned TX021 source")
        if not source.is_file() or _source_sha256(source) != expected:
            raise ValueError(f"long-code build TX021 source pin mismatch: {relative}")
        build_source_hashes[relative] = expected

    restore_image = _repo_path(ROOT / RESTORE_IMAGE, "Board C restore image")
    restore_receipt_path = _repo_path(ROOT / RESTORE_RECEIPT, "Board C restore build receipt")
    restore_receipt = _read_json(restore_receipt_path)
    if (not restore_image.is_file() or
            restore_receipt.get("specimen") != "rx-rawburst-460800-0.1.5" or
            restore_receipt.get("result") != "PASS" or
            restore_receipt.get("image_header_and_checksum") != "PASS" or
            restore_receipt.get("bytes") != restore_image.stat().st_size or
            _sha256(restore_image) != restore_receipt.get("sha256")):
        raise ValueError("exact Board C 0.1.5 recovery image/build receipt does not validate")

    source_off_image = _repo_path(ROOT / SOURCE_OFF_IMAGE, "Board B source-off profile image")
    source_off_receipt_path = _repo_path(
        ROOT / SOURCE_OFF_RECEIPT, "Board B source-off profile build receipt")
    source_off_receipt = _read_json(source_off_receipt_path)
    if (not source_off_image.is_file() or
            source_off_receipt.get("specimen") != "tx-fixed-2412-0.1.18" or
            source_off_receipt.get("result") != "PASS" or
            source_off_receipt.get("image_header_and_checksum") != "PASS" or
            source_off_receipt.get("bytes") != source_off_image.stat().st_size or
            _sha256(source_off_image) != source_off_receipt.get("sha256")):
        raise ValueError("Board B source-off 0.1.18 image/build receipt does not validate")

    return {
        "bank_target": {
            "image_file": _relative(image), "image_sha256": _sha256(image),
            "image_bytes": image.stat().st_size,
            "build_receipt_file": _relative(build_path),
            "build_receipt_sha256": _sha256(build_path),
            "map_receipt_file": _relative(map_path),
            "map_receipt_sha256": _sha256(map_path),
            "checksums_file": _relative(checksums_path),
            "checksums_sha256": _sha256(checksums_path),
            "settings": settings,
        },
        "restore_C": {
            "image_file": _relative(restore_image),
            "image_sha256": _sha256(restore_image),
            "image_bytes": restore_image.stat().st_size,
            "receipt_file": _relative(restore_receipt_path),
            "receipt_sha256": _sha256(restore_receipt_path),
        },
        "source_off_B": {
            "image_file": _relative(source_off_image),
            "image_sha256": _sha256(source_off_image),
            "image_bytes": source_off_image.stat().st_size,
            "receipt_file": _relative(source_off_receipt_path),
            "receipt_sha256": _sha256(source_off_receipt_path),
            "installed_image_readback": "NOT-READ; profile is positively status-identified only",
        },
        "build_source_sha256": build_source_hashes,
    }


def freeze(preflight_dir: Path, run_dir: Path, *,
           now: datetime | None = None) -> dict[str, Any]:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    preflight, preflight_files, ports, identities = _validate_preflight(preflight_dir, now)
    artifacts = _validate_artifacts()
    run_dir = _repo_path(run_dir, "bank smoke run directory")
    if run_dir.exists():
        raise FileExistsError("refusing to overwrite an existing bank smoke evidence directory")
    plan_path = run_dir / "preregistration.json"
    preflight_created = _created_utc(preflight, "preflight collection")
    outputs = {
        "installation_checkpoint": _relative(run_dir / "installation.json"),
        "capture_payload": _relative(run_dir / "capture" / "bank.raw32"),
        "capture_metadata": _relative(run_dir / "capture" / "bank.metadata.bin"),
        "capture_receipt": _relative(run_dir / "capture" / "bank.bank.json"),
        "run_receipt": _relative(run_dir / "run.json"),
        "restoration_receipt": _relative(run_dir / "restoration.json"),
    }
    implementation_hashes: dict[str, str] = {}
    for relative in IMPLEMENTATION_FILES:
        source = _repo_path(ROOT / relative, "host/runtime implementation")
        if not source.is_file():
            raise ValueError(f"missing frozen implementation file: {relative}")
        implementation_hashes[relative] = _source_sha256(source)
    plan = {
        "schema": SCHEMA,
        "mission": "SDR8266-RX-001",
        "result": "NOT-RUN",
        "created_utc": now.isoformat(),
        "claim_class": "PHYSICAL-EXPERIMENT-PLAN",
        "question": "Does one finite 32x64 RAW32 bank complete at 100 ms row spacing with exact acquisition integrity and verified radio-off while Board B is positively verified source-off?",
        "scope": {
            "receiver_alias": "C",
            "source_alias": "B",
            "source_role": "status-only control; never attached to the capture command path",
            "source_commands_during_capture": False,
            "tx_arm_or_start_commands": False,
            "capture_count": 1,
            "custom_transmission": False,
            "all_board_final_radio_off_required": True,
            "esp32_s3_operation": False,
            "pico_or_esp8285_operation": False,
            "unassigned_ports_opened": False,
            "ports_are_locators": True,
        },
        "preflight": {
            "created_utc": _created_utc(preflight, "preflight collection").isoformat(),
            "max_age_seconds_at_run": int(MAX_PREFLIGHT_AGE.total_seconds()),
            "collection": preflight_files["collection"],
            "board_receipts": preflight_files["boards"],
        },
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "initial_profiles": {
            "A": {"version": "0.1.3", "cpu_mhz": 80, "serial_baud": 115200,
                  "channel": 0, "centered": True, "radio": "off"},
            "B": {"version": "0.1.18", "cpu_mhz": 80, "serial_baud": 115200,
                  "channel": 0, "gate_off": True, "radio": "off"},
            "C": {"version": "0.1.5", "cpu_mhz": 160, "serial_baud": 460800,
                  "channel": 0, "centered": True, "radio": "off"},
        },
        "artifacts": artifacts,
        "implementation_file_sha256_normalized_lf": implementation_hashes,
        "outputs": outputs,
        "restore_policy": {
            "restore_board": "C",
            "restore_exact_image_after_any_target_flash_attempt": True,
            "restore_method": "esptool write_flash --verify at 0x0 with flash_size keep, then exact image-length readback SHA-256",
            "full_flash_restore": False,
            "restoration_is_mandatory_after_pass_fail_or_interrupt": True,
            "final_all_board_safe_off": True,
        },
        "fixed_bank_profile": {
            "firmware_version": "BANK32-0.1.2", "cpu_mhz": 80,
            "serial_baud": 115200, "rows": 32, "samples_per_row": 64,
            "metadata_bytes": 640, "first_us": 1000, "period_us": 100000,
            "max_row_lateness_us": 1000, "prefill": "5AA",
            "receiver_lease_ms": 8000, "ready_lease_ms": 1500,
            "longcode_profile": True, "time_sync_metadata": True,
            "source_off": True,
        },
        "interpretation": {
            "acquisition_gate": "all 32 rows pass status/count/marker/metadata CRC/payload CRC/guard/outside/lease and <=1000 us CPU-local schedule-lateness gates; target readback confirms radio-off",
            "source_state_gate": "Board B status is captured before and after; require stopped source, gate off and radio off; no ARM/START commands are sent",
            "source_association": "not tested; source remains status-only and no source command or RF event is scheduled",
            "timing_scope": "device micros/CCOUNT and host transfer timing are not a shared RF/sample clock; row cadence is observed in target CPU-local clocks",
            "rf_calibration": "not established",
        },
        "freeze_inputs": {
            "preflight_collection_sha256": preflight_files["collection"]["sha256"],
            "board_c_restore_profile_source": _relative(ROOT / RESTORE_IMAGE),
        },
    }
    run_dir.mkdir(parents=True, exist_ok=False)
    try:
        _write_new_json(plan_path, plan)
    except Exception:
        # The directory contains only the new plan attempt. Preserve it if the
        # write began so no later call mistakes it for a clean output location.
        raise
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True,
                        help="fresh A/B/C status-only preflight folder")
    parser.add_argument("--run-dir", type=Path, required=True,
                        help="new repository-local evidence folder; plan is preregistration.json")
    args = parser.parse_args()
    try:
        plan = freeze(args.preflight_dir, args.run_dir)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": plan["result"],
        "preregistration_file": _relative(args.run_dir / "preregistration.json"),
        "preregistration_sha256": _sha256(args.run_dir / "preregistration.json"),
        "receiver": plan["ports"]["C"],
        "capture_count": plan["scope"]["capture_count"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
