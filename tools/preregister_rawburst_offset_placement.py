#!/usr/bin/env python3
"""Create a hash-pinned, read-only-preflight plan for the A/B offset-placement screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import identify_rawburst_port  # noqa: E402
from sdr8266.rawburst_placement import (  # noqa: E402
    INTERPRETATION_BOUNDARY, QUESTION, build_schedule, limitations_spec,
    method_spec, registered_gates_spec, stop_criteria_spec,
)
from sdr8266.serialbench import _connect, validate_candidate  # noqa: E402
from sdr8266.txcontrol import _public_info, _read_tx_info, _safe_shutdown  # noqa: E402

PLAN_SCHEMA = "sdr8266-rawburst-offset-placement-preregistration/1"
BUILD_ARTIFACTS = {
    "receiver": {
        "image": "dist/rawburst-selector-0.1.6/sdr8266-rx-rawburst-selector-0.1.6.bin",
        "build_receipt": "evidence/build/rx-rawburst-selector-0.1.6.json",
        "map_receipt": "evidence/build/rawburst-memory-map-selector-0.1.6.json",
        "version": "0.1.6",
        "sha256": "DC19697D4419EBFED8648EF3891793BFF3AC6757F62F28627403C1E439C82996",
    },
    "source": {
        "image": "dist/tx-selector-0.1.20/sdr8266-tx-fixed-2412-selector-0.1.20.bin",
        "build_receipt": "evidence/build/tx-fixed-2412-selector-0.1.20.json",
        "map_receipt": None,
        "version": "0.1.20",
        "sha256": "BF6C7B461DCF2117DA938D8F838DC59B8324DD0AC2727723D45E624661C68A87",
    },
}
RESTORE_ARTIFACTS = {
    "receiver": {
        "image": "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "version": "0.1.3",
        "sha256": "9C34A60DD57009AAA8C948D1094D5523EC91188379C26B9F72530B59F8816FDE",
    },
    "source": {
        "image": "dist/tx-0.1.18/sdr8266-tx-fixed-2412-0.1.18.bin",
        "version": "0.1.18",
        "sha256": "B09CF8EA83371D79746EE87E174FBE67F44F33D3C161A09EBB7F877424F93A2C",
    },
}
IMPLEMENTATION_FILES = (
    "tools/preregister_rawburst_offset_placement.py",
    "tools/run_rawburst_offset_placement.py",
    "tools/analyze_rawburst_offset_placement.py",
    "python/sdr8266/rawburst_placement.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_offset.py",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "specimens/rawburst/src/main.cpp",
    "specimens/rawburst/platformio.ini",
    "specimens/tx/src/main.cpp",
    "specimens/tx/platformio.ini",
    "tools/firmware_receipts.py",
    "tests/test_rawburst_placement.py",
    "tests/test_rawburst_offset_placement_runner.py",
    "tests/test_rawburst_capture.py",
    "tests/test_txcontrol.py",
    "evidence/build/rx-rawburst-selector-0.1.6.json",
    "evidence/build/rawburst-memory-map-selector-0.1.6.json",
    "evidence/build/tx-fixed-2412-selector-0.1.20.json",
    "dist/SHA256SUMS.txt",
    BUILD_ARTIFACTS["receiver"]["image"],
    BUILD_ARTIFACTS["source"]["image"],
    RESTORE_ARTIFACTS["receiver"]["image"],
    RESTORE_ARTIFACTS["source"]["image"],
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _hash_file(relative: str) -> str:
    path = ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"required preregistration input is missing: {relative}")
    return _sha256(path.read_bytes())


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True) + "\n")


def _git_commit() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def _require_clean_tree() -> None:
    status = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=ROOT, text=True).strip()
    if status:
        raise RuntimeError("commit the implementation and build artifacts before preregistering")


def _require_receiver(info: dict[str, Any]) -> None:
    expected = {
        "firmware": "sdr8266-rawburst", "version": "0.1.6", "chip": "ESP8266EX",
        "cpu_mhz": 80, "flash_bytes": 4_194_304, "radio": "off", "channel": 0,
        "rx_pll_offset_units": 0, "map_safe": True, "encoding": "CAP20-LSB20-S10",
        "serial_baud": 115200, "serial_format": "8N1",
    }
    for key, value in expected.items():
        if info.get(key) != value:
            raise RuntimeError(f"Board A receiver profile mismatch at {key}: {info.get(key)!r}")
    if info.get("phy_xtal_selector_known") is True and info.get("phy_xtal_selector") not in {0, 1, 2}:
        raise RuntimeError("Board A reported an invalid prior PHY crystal selector")


def _require_source(info: dict[str, Any]) -> None:
    expected = {
        "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.20",
        "chip": "ESP8266EX", "cpu_mhz": 80, "flash_bytes": 4_194_304,
        "radio": "off", "channel": 0, "center_mhz": 0,
        "tx_pll_offset_supported": True, "tx_pll_offset_max_units": 12,
        "tx_pll_offset_units": 0,
    }
    for key, value in expected.items():
        if info.get(key) != value:
            raise RuntimeError(f"Board B source profile mismatch at {key}: {info.get(key)!r}")
    if not _safe_shutdown(info):
        raise RuntimeError("Board B source did not report all shutdown checks passing")
    if "rawburst-window" not in set(str(info.get("capabilities", "")).split(",")):
        raise RuntimeError("Board B does not advertise the fixed rawburst-window mode")
    if info.get("phy_xtal_selector_known") is True and info.get("phy_xtal_selector") not in {0, 1, 2}:
        raise RuntimeError("Board B reported an invalid prior PHY crystal selector")


def _receiver_status(port: str, alias: str, baud: int = 115200) -> dict[str, Any]:
    info = identify_rawburst_port(port, baud=baud)
    if alias == "Board A":
        _require_receiver(info)
    return {
        "mission": "SDR8266-RX-001", "claim_class": "PHYSICAL",
        "result": "PASS", "created_utc": datetime.now(timezone.utc).isoformat(),
        "device_alias": alias, "port": port,
        "host_baud": baud,
        "firmware": info, "capture_started": False, "rf_stimulus_used": False,
        "scope": "Status-only CH340 rawburst identity and radio-off check.",
    }


def _source_status(port: str) -> dict[str, Any]:
    validate_candidate(port)
    with _connect(port, 115200, timeout=0.25) as serial_port:
        info = _read_tx_info(serial_port)
    _require_source(info)
    status = {
        "result": "PASS", "claim_class": "PHYSICAL", "device_alias": "Board B",
        "action": "status", "port": port, "firmware": _public_info(info),
        "radio_off_verified": True, "shutdown_checks_passed": True,
        "rf_stimulus_used": False,
        "scope": "Status-only TX INFO check; no arm/start command was sent.",
    }
    return status


def create_preregistration(board_a_port: str, board_b_port: str,
                           output_dir: Path, seed: int = 8266,
                           board_c_port: str | None = None,
                           board_c_baud: int = 460800) -> dict[str, Any]:
    _require_clean_tree()
    output_dir = output_dir.resolve()
    if not output_dir.is_relative_to(ROOT):
        raise ValueError("output directory must remain inside this repository")
    if board_a_port.casefold() == board_b_port.casefold():
        raise ValueError("Board A and Board B must use distinct current CH340 ports")
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    for relative, expected in ((BUILD_ARTIFACTS["receiver"]["image"], BUILD_ARTIFACTS["receiver"]["sha256"]),
                               (BUILD_ARTIFACTS["source"]["image"], BUILD_ARTIFACTS["source"]["sha256"])):
        if _hash_file(relative) != expected:
            raise RuntimeError(f"firmware image does not match its frozen build identity: {relative}")
    if board_c_baud not in {115200, 460800}:
        raise ValueError("Board C status baud must be 115200 or 460800")
    if board_c_port and board_c_port.casefold() in {
            board_a_port.casefold(), board_b_port.casefold()}:
        raise ValueError("Board C status port must differ from Board A and Board B")
    schedule = build_schedule(seed)
    implementation_hashes = {relative: _hash_file(relative) for relative in IMPLEMENTATION_FILES}
    image_identities = {
        role: {
            **artifact,
            "image_sha256": _hash_file(artifact["image"]),
            "build_receipt_sha256": _hash_file(artifact["build_receipt"]),
            **({"map_receipt_sha256": _hash_file(artifact["map_receipt"])}
               if artifact["map_receipt"] else {}),
        }
        for role, artifact in BUILD_ARTIFACTS.items()
    }
    restoration_identities = {
        role: {**artifact, "image_sha256": _hash_file(artifact["image"])}
        for role, artifact in RESTORE_ARTIFACTS.items()
    }
    for role, artifact in restoration_identities.items():
        if artifact["image_sha256"] != artifact["sha256"]:
            raise RuntimeError(f"restoration image does not match its pinned hash for {role}")
    status_files: dict[str, dict[str, str]] = {}
    board_a = _receiver_status(board_a_port, "Board A")
    board_b = _source_status(board_b_port)
    status_values: dict[str, dict[str, Any]] = {"receiver": board_a, "source": board_b}
    if board_c_port:
        status_values["board_c"] = _receiver_status(board_c_port, "Board C", board_c_baud)
    output_dir.mkdir(parents=True, exist_ok=False)
    preflight_dir = output_dir / "preflight"
    preflight_dir.mkdir()
    for role, status in status_values.items():
        filename = f"{role.replace('_', '-')}-status.json"
        _write_json(preflight_dir / filename, status)
        relative = (preflight_dir / filename).relative_to(ROOT).as_posix()
        status_files[role] = {"path": relative, "sha256": _hash_file(relative)}

    plan = {
        "schema": PLAN_SCHEMA,
        "experiment_id": "RAWBURST-OFFSET-PLACEMENT-BOARD-AB-001",
        "claim_class": "PREREGISTERED-PHYSICAL-EXPERIMENT",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": _git_commit(),
        "question": QUESTION,
        "interpretation_boundary": INTERPRETATION_BOUNDARY,
        "profiles": {
            "receiver": {"device_alias": "Board A", "port": board_a_port,
                         "required_firmware": "rawburst 0.1.6 / 80 MHz / 115200 baud"},
            "source": {"device_alias": "Board B", "port": board_b_port,
                       "required_firmware": "TX 0.1.20 / 80 MHz / 115200 baud"},
            "optional_board_c_status_only": status_files.get("board_c"),
        },
        "preflight_status_files": status_files,
        "firmware_artifacts": image_identities,
        "implementation_files_sha256": implementation_hashes,
        "method": method_spec(),
        "registered_gates": registered_gates_spec(),
        "stop_criteria": stop_criteria_spec(),
        "restoration": {
            "tool": "esptool.py v4.14.0 write_flash --verify --flash_size keep 0x0; read back exactly the image byte length and compare SHA-256; query firmware INFO/STATUS radio-off afterward",
            "artifacts": restoration_identities,
            "board_a": "Restore privately verified pre-run rawburst 0.1.3 / 80 MHz; verify image readback, INFO identity, center and radio-off.",
            "board_b": "Restore TX 0.1.18 / 80 MHz; verify image readback, STATUS identity, shutdown checks and radio-off.",
            "board_c": "Do not flash or reset Board C for this experiment.",
        },
        "schedule_seed": seed,
        "schedule": schedule,
        "result": "NOT-RUN",
        "evidence_output_dir": output_dir.relative_to(ROOT).as_posix(),
        "limitations": limitations_spec(),
    }
    _write_json(output_dir / "preregistration.json", plan)
    plan["preregistration_file"] = (output_dir / "preregistration.json").relative_to(ROOT).as_posix()
    plan["preregistration_sha256"] = _hash_file(plan["preregistration_file"])
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-a-port", required=True,
                        help="current CH340 port positively identifying Board A on rawburst 0.1.6")
    parser.add_argument("--board-b-port", required=True,
                        help="current CH340 port positively identifying Board B on TX 0.1.20")
    parser.add_argument("--board-c-port", help="optional current CH340 port for status-only Board C identification")
    parser.add_argument("--board-c-baud", type=int, choices=(115200, 460800), default=460800,
                        help="status baud for Board C; current retained profile is 460800")
    parser.add_argument("--seed", type=int, default=8266)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "evidence" / "physical" / "esp8266-offset-placement-20261130")
    args = parser.parse_args()
    try:
        plan = create_preregistration(args.board_a_port, args.board_b_port,
                                      args.output_dir, args.seed, args.board_c_port,
                                      args.board_c_baud)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps({"result": "FROZEN_PENDING_COMMIT", "output_dir": plan["evidence_output_dir"],
                      "schedule_entries": len(plan["schedule"]),
                      "preregistration_sha256": plan["preregistration_sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
