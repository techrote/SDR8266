#!/usr/bin/env python3
"""Freeze the radio-free, three-board UART SYNC latency diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT / "python"))

from sdr8266 import uart_sync_diagnostic as method  # noqa: E402


RESTORE_ARTIFACTS = {
    "A": {
        "firmware": "sdr8266-rawburst", "version": "0.1.3", "cpu_mhz": 80,
        "baud": 115200, "specimen": "rx-rawburst-0.1.3",
        "image_file": "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "receipt_file": "evidence/build/rx-rawburst-0.1.3.json",
    },
    "B": {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18", "cpu_mhz": 80,
        "baud": 115200, "specimen": "tx-fixed-2412-0.1.18",
        "image_file": "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "receipt_file": "evidence/build/tx-fixed-2412-0.1.18.json",
    },
    "C": {
        "firmware": "sdr8266-rawburst", "version": "0.1.5", "cpu_mhz": 160,
        "baud": 460800, "specimen": "rx-rawburst-460800-0.1.5",
        "image_file": "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "receipt_file": "evidence/build/rx-rawburst-460800-0.1.5.json",
    },
}

DIAGNOSTIC_RECEIPTS = {
    115200: "evidence/build/uart-sync-diagnostic-0.1.0-115200.json",
    460800: "evidence/build/uart-sync-diagnostic-0.1.0-460800.json",
}

IMPLEMENTATION_FILES = (
    "specimens/uart-sync-diagnostic-0.1.0/src/main.cpp",
    "specimens/uart-sync-diagnostic-0.1.0/platformio.ini",
    "specimens/uart-sync-diagnostic-0.1.0/README.md",
    "tools/build_uart_sync_diagnostic.py",
    "tools/preregister_uart_sync_diagnostic.py",
    "tools/run_uart_sync_diagnostic.py",
    "tools/analyze_uart_sync_diagnostic.py",
    "python/sdr8266/uart_sync_diagnostic.py",
    "python/sdr8266/duplex_clock_alignment.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/txcontrol.py",
    "tools/prepare_raw32_preflight.py",
    "tests/test_uart_sync_diagnostic.py",
    "tests/test_uart_sync_diagnostic_analysis.py",
    "tests/test_uart_sync_diagnostic_runner.py",
    "tests/test_preregister_uart_sync_diagnostic.py",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _sha256_text(path: Path) -> str:
    """Hash UTF-8 text with platform line endings normalized to LF."""
    with path.open("r", encoding="utf-8", newline=None) as handle:
        content = handle.read()
    return hashlib.sha256(content.encode("utf-8")).hexdigest().upper()


def _repo_path(value: str | Path, label: str) -> Path:
    candidate = Path(value)
    candidate = (ROOT / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        raise ValueError(f"{label} escapes the SDR8266 repository")
    return candidate


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _age_seconds(value: Any) -> float:
    if not isinstance(value, str):
        raise ValueError("preflight creation time is missing")
    created = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if created.tzinfo is None:
        raise ValueError("preflight creation time must include a timezone")
    age = (datetime.now(timezone.utc) - created.astimezone(timezone.utc)).total_seconds()
    if age < -5 or age > 600:
        raise ValueError("status-only preflight must be at most ten minutes old at plan freeze")
    return max(0.0, age)


def _validate_preflight(directory: Path) -> dict[str, Any]:
    directory = _repo_path(directory, "preflight directory")
    collection_path = directory / "collection.json"
    collection = _read_json(collection_path, "preflight collection")
    safe_off = collection.get("preflight_safe_off", {})
    ports = collection.get("selected_ports", {})
    identities = collection.get("usb_identity_sha256_by_alias", {})
    if (collection.get("schema") != "sdr8266-raw32-preflight-collection/1" or
            collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            not isinstance(safe_off, dict) or set(safe_off) != set(method.BOARDS) or
            not isinstance(ports, dict) or set(ports) != set(method.BOARDS) or
            not isinstance(identities, dict) or set(identities) != set(method.BOARDS)):
        raise ValueError("preflight must pass all three ESP8266 identity/profile/radio-off checks")
    if len({str(ports[board]).casefold() for board in method.BOARDS}) != 3:
        raise ValueError("preflight must bind three distinct transient port locators")
    normalized_identities = {board: str(identities[board]).upper()
                             for board in method.BOARDS}
    if (len(set(normalized_identities.values())) != 3 or
            any(re.fullmatch(r"[0-9A-F]{64}", value) is None
                for value in normalized_identities.values())):
        raise ValueError("preflight must bind three distinct saved USB fingerprints")

    board_receipts: dict[str, dict[str, str]] = {}
    for board in method.BOARDS:
        safe = safe_off[board]
        identity = str(identities[board]).upper()
        if (safe.get("device_alias") != f"Board {board}" or
                safe.get("result") != "PASS" or
                safe.get("radio_off_verified") is not True or
                safe.get("port") != ports[board] or
                str(safe.get("usb_identity_sha256", "")).upper() != identity):
            raise ValueError(f"Board {board} safe-off receipt does not match its identity binding")
        board_path = directory / f"board-{board.lower()}.json"
        receipt = _read_json(board_path, f"Board {board} preflight")
        info = receipt.get("firmware", {})
        expected = RESTORE_ARTIFACTS[board]
        host_baud = receipt.get("host_serial", {}).get("baud")
        profile_ok = (
            receipt.get("result") == "PASS" and
            receipt.get("device_alias") == f"Board {board}" and
            receipt.get("port") == ports[board] and
            str(receipt.get("usb_identity_sha256", "")).upper() == identity and
            receipt.get("capture_started") is False and
            receipt.get("rf_stimulus_used") is False and
            info.get("firmware") == expected["firmware"] and
            info.get("version") == expected["version"] and
            info.get("chip") == "ESP8266EX" and
            info.get("flash_bytes") == 4_194_304 and
            info.get("cpu_mhz") == expected["cpu_mhz"] and
            info.get("channel") == 0 and info.get("radio") == "off" and
            host_baud == expected["baud"])
        if not profile_ok:
            raise ValueError(f"Board {board} preflight profile differs from its exact restore profile")
        if board in "AC" and (info.get("rx_pll_offset_units") != 0 or
                               info.get("map_safe") is not True):
            raise ValueError(f"Board {board} receiver is not centered with a safe map")
        if board == "B" and (info.get("tx_pll_offset_units") != 0 or
                              info.get("tone_gate_off_readback") is not True or
                              info.get("tx_clock_readback") is not False or
                              info.get("shutdown_checks_passed") is not True or
                              receipt.get("radio_off_verified") is not True):
            raise ValueError("Board B is not the exact stopped/off TX 0.1.18 profile")
        board_receipts[board] = {
            "file": _relative(board_path), "sha256": _sha256(board_path)}

    if not all(safe_off[board]["radio_off_verified"] is True for board in method.BOARDS):
        raise ValueError("all three boards must be radio-off at plan freeze")
    return {
        "collection": {"file": _relative(collection_path), "sha256": _sha256(collection_path)},
        "boards": board_receipts,
        "age_seconds_at_freeze": _age_seconds(collection.get("created_utc")),
        "ports": {board: str(ports[board]) for board in method.BOARDS},
        "usb_identity_sha256_by_alias": {board: str(identities[board]).upper()
                                         for board in method.BOARDS},
    }


def _validated_target(receipt_path_value: str, baud: int) -> dict[str, Any]:
    receipt_path = _repo_path(receipt_path_value, f"{baud} baud target receipt")
    if _relative(receipt_path) != DIAGNOSTIC_RECEIPTS[baud]:
        raise ValueError(f"{baud} baud target receipt path differs from the pinned build receipt")
    receipt = _read_json(receipt_path, f"{baud} baud target receipt")
    if (receipt.get("claim_class") != "TARGET-BUILD" or
            receipt.get("result") != "PASS" or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("specimen") != f"uart-sync-diagnostic-0.1.0-{baud}" or
            receipt.get("execution_scope") !=
                "Built and ESP8266 image-validated; not flashed or run on hardware"):
        raise ValueError(f"{baud} baud target receipt is not a passing build-only receipt")
    settings = receipt.get("settings", {})
    expected_settings = {
        "runtime_serial_baud": str(baud),
        "runtime_serial_format": "8N1",
        "cpu_hz": "80000000L",
        "flash_hz": "40000000L",
        "flash_mode": "dout",
        "platform": "espressif8266@4.2.1",
        "framework": "framework-arduinoespressif8266 @ 3.30102.0",
        "board_profile": "esp12e",
    }
    if any(settings.get(key) != expected for key, expected in expected_settings.items()):
        raise ValueError(f"{baud} baud target settings differ from the frozen profile")
    expected_source = "specimens/uart-sync-diagnostic-0.1.0/src/main.cpp"
    expected_platformio = "specimens/uart-sync-diagnostic-0.1.0/platformio.ini"
    if (receipt.get("source_file") != expected_source or
            receipt.get("platformio_file") != expected_platformio or
            receipt.get("source_sha256") != _sha256_text(_repo_path(expected_source, "diagnostic source")) or
            receipt.get("platformio_sha256") != _sha256_text(_repo_path(expected_platformio, "diagnostic PlatformIO config")) or
            receipt.get("environment") != f"uart_sync_diag_0_1_0_{baud}"):
        raise ValueError(f"{baud} baud receipt does not bind its exact source, config, and environment")
    expected_image_file = f"sdr8266-uart-sync-diagnostic-0.1.0-{baud}.bin"
    expected_image_path = f"dist/uart-sync-diagnostic-0.1.0/{expected_image_file}"
    if (receipt.get("artifact_path") != expected_image_path or
            receipt.get("artifact_file") != expected_image_file or
            receipt.get("firmware_file") != expected_image_file):
        raise ValueError(f"{baud} baud receipt does not bind the expected diagnostic image path/name")
    image_path = _repo_path(expected_image_path, "diagnostic image")
    image_bytes = image_path.stat().st_size if image_path.is_file() else None
    image_sha256 = _sha256(image_path) if image_path.is_file() else None
    if (not image_path.is_file() or
            receipt.get("artifact_bytes") != image_bytes or
            receipt.get("bytes") != image_bytes or
            receipt.get("artifact_sha256") != image_sha256 or
            receipt.get("sha256") != image_sha256):
        raise ValueError(f"{baud} baud diagnostic image is missing or changed")
    expected_target = {
        "platform": "espressif8266@4.2.1",
        "framework": "arduino-esp8266 3.30102.0",
        "board": "esp12e",
        "cpu_hz": 80_000_000,
        "runtime_baud": baud,
        "serial_format": "8N1",
        "sync_response_lengths": [9, 41, 73],
        "radio_initialization": "NONE_IN_TARGET_SOURCE",
        "transmitter_api": "NONE_IN_TARGET_SOURCE",
    }
    if receipt.get("target") != expected_target:
        raise ValueError(f"{baud} baud receipt target metadata differs from the frozen profile")
    return {
        "image_file": _relative(image_path),
        "image_sha256": image_sha256,
        "image_bytes": image_bytes,
        "receipt_file": _relative(receipt_path),
        "receipt_sha256": _sha256(receipt_path),
        "source_file": receipt["source_file"],
        "source_sha256": receipt["source_sha256"],
        "platformio_file": receipt["platformio_file"],
        "platformio_sha256": receipt["platformio_sha256"],
        "environment": receipt["environment"],
        "baud": baud,
        "serial_format": "8N1",
    }


def _validated_restore(board: str) -> dict[str, Any]:
    expected = RESTORE_ARTIFACTS[board]
    image_path = _repo_path(expected["image_file"], f"Board {board} restore image")
    receipt_path = _repo_path(expected["receipt_file"], f"Board {board} restore receipt")
    receipt = _read_json(receipt_path, f"Board {board} restore receipt")
    if (not image_path.is_file() or receipt.get("claim_class") != "TARGET-BUILD" or
            receipt.get("result") != "PASS" or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("specimen") != expected["specimen"] or
            receipt.get("bytes") != image_path.stat().st_size or
            receipt.get("sha256") != _sha256(image_path)):
        raise ValueError(f"Board {board} exact application restore artifact failed its build binding")
    return {
        **expected,
        "image_bytes": image_path.stat().st_size,
        "image_sha256": _sha256(image_path),
        "receipt_sha256": _sha256(receipt_path),
    }


def create_plan(preflight_dir: Path, output: Path, seed: int | None = None) -> dict[str, Any]:
    output = _repo_path(output, "preregistration output")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite frozen plan: {output}")
    preflight = _validate_preflight(preflight_dir)
    selected_seed = secrets.randbelow(2**31) if seed is None else seed
    schedule = method.make_schedule(selected_seed)
    targets = {str(baud): _validated_target(DIAGNOSTIC_RECEIPTS[baud], baud)
               for baud in method.BAUDS}
    restores = {board: _validated_restore(board) for board in method.BOARDS}
    source_hashes = {}
    for relative in IMPLEMENTATION_FILES:
        path = _repo_path(relative, "implementation source")
        if not path.is_file():
            raise FileNotFoundError(f"required implementation source does not exist: {relative}")
        source_hashes[relative] = _sha256_text(path)
    plan = {
        "schema": method.PLAN_SCHEMA,
        "result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "repository_head": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True,
            capture_output=True, text=True).stdout.strip(),
        "claim_class": "PHYSICAL-EXPERIMENT-PLAN",
        "question": (
            "Does host-visible non-device RTT increase with exact SYNC reply length at the nominal 8N1 serialization slope, and what software clock-map uncertainty does this serial-only diagnostic image achieve under the selected numerical budget?"),
        "scope": method.EXPECTED_SCOPE,
        "preflight": {
            "collection": preflight["collection"],
            "board_receipts": preflight["boards"],
            "age_seconds_at_freeze": preflight["age_seconds_at_freeze"],
            "max_age_seconds_at_run": 1800,
        },
        "boards": {
            board: {
                "port_at_preflight": preflight["ports"][board],
                "usb_identity_sha256": preflight["usb_identity_sha256_by_alias"][board],
                "restore_profile": RESTORE_ARTIFACTS[board],
            } for board in method.BOARDS
        },
        "artifacts": {
            "diagnostic_by_baud": targets,
            "restore_by_board": restores,
        },
        "schedule_seed": selected_seed,
        "schedule": schedule,
        "analysis_plan": method.EXPECTED_ANALYSIS_PLAN,
        "implementation_file_sha256": source_hashes,
        "gates": {
            "acquisition_integrity": "all planned cells and six exchanges/cell must be retained; binary reply marker, exact length, deterministic padding, monotonic host times, and nonnegative device-subtracted RTT must pass",
            "serialization_model": "for each board/baud/block, medians across 9/41/73 bytes must be strictly increasing and OLS slope must be within +/-20% of 10/baud ns per byte",
            "diagnostic_clock_map": "for 9-byte/460800 only, each A/B/C diagnostic-image DeviceClockMap uncertainty <=1.25 ms and B+A and B+C sums <=2.5 ms; this does not qualify a later firmware session",
            "source_association": "NOT-RUN; no RF source command or acquisition is part of this diagnostic",
            "restoration": "all three exact original application images must read back at their frozen SHA-256, followed by fresh identity/profile and radio-off checks",
        },
        "outputs": {
            "installation": _relative(output.parent / "installation.json"),
            "run": _relative(output.parent / "run.json"),
            "analysis": _relative(output.parent / "analysis.json"),
            "restoration": _relative(output.parent / "restoration.json"),
            "postflight_dir": _relative(output.parent / "postflight"),
        },
        "notes": [
            "The target source has no Wi-Fi, PHY, receiver, transmitter, or RF calls.",
            "The pinned Arduino core disables Wi-Fi at boot; target INFO does not read back radio state.",
            "Port names are transient locators; revalidate each saved USB fingerprint before every flash/open.",
            "No Pico or ESP32-S3 endpoint is in this plan.",
            "A slope matching nominal UART serialization does not separate USB/driver latency or path asymmetry from the total intercept.",
            "A diagnostic-image clock map does not survive the reset/restoration into another firmware session; any later source/RX experiment must map clocks in its own instrumented session.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--schedule-seed", type=int)
    args = parser.parse_args()
    plan = create_plan(args.preflight_dir, args.output, args.schedule_seed)
    print(json.dumps({"result": plan["result"], "plan": str(args.output),
                      "schedule_seed": plan["schedule_seed"],
                      "schedule_cells": len(plan["schedule"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
