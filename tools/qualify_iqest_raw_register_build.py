#!/usr/bin/env python3
"""Bind the bounded raw-register image and linked-memory receipt to source."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "rxrawreg": {
        "cpu_mhz": 80, "binary": ".pio/build/rxrawreg/firmware.bin",
        "firmware_version": "0.2.0-rawreg", "accept_ccount": False,
    },
    "rxrawreg160": {
        "cpu_mhz": 160, "binary": ".pio/build/rxrawreg160/firmware.bin",
        "firmware_version": "0.2.0-rawreg", "accept_ccount": False,
    },
    "rxrawreg160timing": {
        "cpu_mhz": 160, "binary": ".pio/build/rxrawreg160timing/firmware.bin",
        "firmware_version": "0.2.1-rawreg", "accept_ccount": True,
    },
    "rxrawreg160accept": {
        "cpu_mhz": 160, "binary": ".pio/build/rxrawreg160accept/firmware.bin",
        "firmware_version": "0.2.2-rawreg", "accept_ccount": True,
        "accept_ack": True,
    },
}
MAP_SCHEMA = "sdr8266-iqest-raw-register-memory-map-v1"
REQUIRED_MAP_CHECKS = (
    "buffer_size_exact", "buffer_in_bss", "buffer_zero_initialized",
    "buffer_aligned", "heap_follows_bss", "static_headroom_at_least_16k",
)
SOURCE_PATHS = (
    "specimens/rx/src/rawreg_main.cpp",
    "specimens/rx/platformio.ini",
    "python/sdr8266/iqest_register_model.py",
    "python/sdr8266/iqest_raw_replay.py",
    "python/sdr8266/rxwire.py",
    "tools/qualify_iqest_raw_register_map.py",
    "tools/qualify_iqest_raw_register_build.py",
    "tools/flash_iqest_raw_candidate.py",
    "tools/restore_iqest_raw_candidate.py",
    "tools/restore_iqest_raw_candidate_v2.py",
    "tools/preflight_iqest_source_association.py",
    "tools/capture_iqest_raw_registers.py",
    "tools/replay_iqest_raw_register_capture.py",
    "tools/qualify_iqest_command_accept_timing.py",
    "tools/finalize_iqest_command_accept_timing.py",
    "tools/closeout_iqest_command_accept_timing.py",
    "research/iqest-command-accept-timing-001/PLAN.json",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _validate_binary_matches_build(environment: str, binary_path: Path) -> None:
    spec = EXPECTED[environment]
    built_binary = (ROOT / "specimens/rx" / spec["binary"]).resolve()
    if not built_binary.is_file():
        raise ValueError(
            f"PlatformIO binary for {environment} does not exist: {built_binary}"
        )
    if _sha256(binary_path) != _sha256(built_binary):
        raise ValueError(
            f"candidate image does not match the PlatformIO {environment} binary"
        )


def _committed_source_sha256(relative_path: str) -> str:
    """Hash committed blob bytes so Windows checkout EOL conversion is irrelevant."""
    blob = subprocess.check_output(
        ["git", "show", f"HEAD:{relative_path}"], cwd=ROOT
    )
    return hashlib.sha256(blob).hexdigest().upper()


def _environment_section(config: str, environment: str) -> str:
    marker = f"[env:{environment}]"
    if marker not in config:
        raise ValueError(f"PlatformIO configuration is missing {marker}")
    start = config.index(marker) + len(marker)
    end = config.find("\n[env:", start)
    return config[start:] if end < 0 else config[start:end]


def _validate_map_receipt(map_receipt: dict[str, Any], elf_sha256: str) -> None:
    checks = map_receipt.get("checks")
    headroom = map_receipt.get("linked_static_headroom_bytes")
    if (map_receipt.get("schema") != MAP_SCHEMA
            or map_receipt.get("result") != "PASS"
            or map_receipt.get("elf_sha256") != elf_sha256
            or map_receipt.get("raw_register_capacity") != 1024
            or map_receipt.get("raw_register_record_bytes") != 12
            or map_receipt.get("raw_register_buffer_bytes") != 12_288
            or map_receipt.get("minimum_runtime_free_heap_bytes") != 12_288
            or map_receipt.get("minimum_static_dram_headroom_bytes") != 16_384
            or isinstance(headroom, bool) or not isinstance(headroom, int)
            or headroom < 16_384
            or map_receipt.get("issues") != []
            or not isinstance(checks, dict)
            or any(checks.get(name) is not True for name in REQUIRED_MAP_CHECKS)):
        raise ValueError("linked-memory receipt does not prove the required raw-register layout and headroom")


def qualify_build(environment: str, elf_path: Path, binary_path: Path,
                  map_receipt_path: Path) -> dict[str, Any]:
    if environment not in EXPECTED:
        raise ValueError(f"unsupported raw-register environment {environment!r}")
    spec = EXPECTED[environment]
    elf_path = elf_path.resolve()
    binary_path = binary_path.resolve()
    map_receipt_path = map_receipt_path.resolve()
    config_path = ROOT / "specimens/rx/platformio.ini"
    config = config_path.read_text(encoding="utf-8")
    section = _environment_section(config, environment)
    expected_f_cpu = f"board_build.f_cpu = {spec['cpu_mhz']}000000L"
    required_flags = [
        "-D SDR_RX_RAW_REGISTER_CAPTURE=1",
        f'-D SDR_FIRMWARE_VERSION=\\"{spec["firmware_version"]}\\"',
        "-D SDR_SERIAL_BAUD=115200",
    ]
    if spec["accept_ccount"]:
        required_flags.append("-D SDR_RX_RAWREG_ACCEPT_CCOUNT=1")
    if spec.get("accept_ack"):
        required_flags.append("-D SDR_RX_RAWREG_ACCEPT_ACK=1")
    missing = [flag for flag in required_flags if flag not in section]
    if expected_f_cpu not in section or missing:
        raise ValueError(
            f"environment {environment} does not match its pinned candidate settings; "
            f"missing flags={missing}, expected={expected_f_cpu}"
        )
    if "build_src_filter = -<*> +<rawreg_main.cpp>" not in section:
        raise ValueError(
            f"environment {environment} must compile only rawreg_main.cpp"
        )
    if not elf_path.is_file() or not binary_path.is_file():
        raise ValueError("candidate ELF or firmware image does not exist")
    _validate_binary_matches_build(environment, binary_path)
    map_receipt = json.loads(map_receipt_path.read_text(encoding="utf-8"))
    elf_sha = _sha256(elf_path)
    if not isinstance(map_receipt, dict):
        raise ValueError("linked-memory receipt must contain a JSON object")
    _validate_map_receipt(map_receipt, elf_sha)
    status = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=ROOT, text=True
    )
    if status.strip():
        raise ValueError("build receipt requires a clean committed checkout")
    hashes = {relative: _committed_source_sha256(relative) for relative in SOURCE_PATHS}
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    return {
        "schema": "sdr8266-iqest-raw-register-build-v1",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit_at_build": commit,
        "environment": environment,
        "cpu_mhz": spec["cpu_mhz"],
        "serial_baud": 115200,
        "firmware_version": spec["firmware_version"],
        "target_execution": "NOT_RUN",
        "image": {
            "path": binary_path.relative_to(ROOT).as_posix(),
            "bytes": binary_path.stat().st_size,
            "sha256": _sha256(binary_path),
        },
        "elf": {"path": elf_path.relative_to(ROOT).as_posix(), "sha256": elf_sha},
        "memory_map_receipt": {
            "path": map_receipt_path.relative_to(ROOT).as_posix(),
            "sha256": _sha256(map_receipt_path),
            "result": map_receipt["result"],
            "linked_static_headroom_bytes": map_receipt["linked_static_headroom_bytes"],
        },
        "source_hash_method": "SHA-256 of committed Git blob bytes at source_commit_at_build",
        "source_sha256": hashes,
        "scope": (
            "Pinned candidate image build and linked layout only. No flash, "
            "target execution, physical capture, or RF output is established."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=tuple(EXPECTED), required=True)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--map-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = qualify_build(args.environment, args.elf, args.binary,
                               args.map_receipt)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError,
            json.JSONDecodeError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
