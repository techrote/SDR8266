#!/usr/bin/env python3
"""Validate and preserve the isolated rawburst 0.1.9 PREPARE/GO target build."""

from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ENVIRONMENT = "rawburst019080raw32"
SPECIMEN = ROOT / "specimens" / "rawburst019"
SOURCE = SPECIMEN / "src" / "main.cpp"
PLATFORMIO = SPECIMEN / "platformio.ini"
ELF = SPECIMEN / ".pio" / "build" / ENVIRONMENT / "firmware.elf"
IMAGE = SPECIMEN / ".pio" / "build" / ENVIRONMENT / "firmware.bin"
MAP_RECEIPT = ROOT / "evidence" / "build" / "rawburst-memory-map-0.1.9-raw32.json"
DEFAULT_BINARY_DIR = ROOT / "dist" / "rawburst-0.1.9"
DEFAULT_RECEIPT = ROOT / "evidence" / "build" / "rx-rawburst-raw32-prepare-go-0.1.9.json"
ARTIFACT_NAME = "sdr8266-rx-rawburst-raw32-prepare-go-0.1.9.bin"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _canonical_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode()).hexdigest().upper()


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          check=True, timeout=120)


def _tool(name: str) -> str:
    # esptool 4.x registers its console script as ``esptool.py`` on POSIX,
    # while PlatformIO/Windows environments commonly expose ``esptool.exe``.
    # Accept both names so the pinned build frontend resolves consistently.
    executable_names = [name]
    if name == "esptool":
        executable_names.append("esptool.py")
    candidates = [shutil.which(executable) for executable in executable_names]
    script_dirs = (Path(sys.prefix) / "Scripts",
                   Path.home() / ".platformio" / "penv" / "Scripts",
                   Path(sys.prefix) / "bin",
                   Path.home() / ".platformio" / "penv" / "bin")
    for script_dir in script_dirs:
        for executable in executable_names:
            candidates.append(str(script_dir / executable))
            if executable.endswith(".py"):
                candidates.append(str(script_dir / f"{executable}.exe"))
            else:
                candidates.append(str(script_dir / f"{executable}.exe"))
    found = next((candidate for candidate in candidates
                  if candidate and Path(candidate).is_file()), None)
    if not found:
        raise RuntimeError(f"{name} executable was not found")
    return found


def _settings() -> tuple[dict[str, Any], list[str]]:
    config = configparser.ConfigParser(interpolation=None)
    config.read(PLATFORMIO, encoding="utf-8")
    values = config[f"env:{ENVIRONMENT}"]
    flags = [item.strip() for item in values.get("build_flags", "").splitlines()
             if item.strip()]
    version = next((re.search(r'SDR_FIRMWARE_VERSION=\\?"([0-9.]+)\\?"', item)
                    for item in flags if "SDR_FIRMWARE_VERSION" in item), None)
    required = {
        "-D SDR_RAWBURST_ENABLE_RAW32=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO=1",
    }
    if (version is None or version.group(1) != "0.1.9" or
            values.get("board") != "esp12e" or values.get("framework") != "arduino" or
            values.get("platform") != "espressif8266@4.2.1" or
            values.get("board_build.f_cpu") != "80000000L" or
            values.get("board_build.f_flash") != "40000000L" or
            values.get("board_build.flash_mode") != "dout" or
            "framework-arduinoespressif8266 @ 3.30102.0" not in
            values.get("platform_packages", "") or not required.issubset(flags)):
        raise ValueError("rawburst 0.1.9 target settings differ from the pinned PREPARE/GO profile")
    source = SOURCE.read_text(encoding="utf-8")
    for marker in ("RAW32 PREPARE", "RAW32 GO", "RAW32READY", "RAW32END",
                   "kRaw32ReadyLeaseMs = 1500u", "preparedCapture.valid = false"):
        if marker not in source:
            raise ValueError(f"rawburst 0.1.9 source is missing protocol safety marker: {marker}")
    settings: dict[str, Any] = {
        "platform": values.get("platform"),
        "framework": values.get("platform_packages", "").strip(),
        "board_profile": values.get("board"),
        "cpu_hz": values.get("board_build.f_cpu"),
        "flash_hz": values.get("board_build.f_flash"),
        "flash_mode": values.get("board_build.flash_mode"),
        "runtime_serial_baud": "115200",
        "runtime_serial_format": "8N1",
        "max_samples": 2048,
        "raw32_encoding": "raw32-le-u32",
        "prefill_patterns": ["5AA", "A55"],
        "prefill_readback_words": 2048,
        "raw32_prepare_go": True,
        "ready_lease_ms": 1500,
        "go_policy": "sequence+nonce token consumed before one capture; malformed/replay/expired requests force radio-off",
    }
    return settings, flags


def build_receipt(binary_dir: Path, receipt_path: Path, *, force: bool = False) -> dict[str, Any]:
    for path in (SOURCE, PLATFORMIO, ELF, IMAGE, MAP_RECEIPT):
        if not path.is_file():
            raise FileNotFoundError(f"required build input is missing: {path.relative_to(ROOT)}")
    map_receipt = json.loads(MAP_RECEIPT.read_text(encoding="utf-8"))
    if map_receipt.get("result") != "PASS" or map_receipt.get("elf_sha256") != _sha256(ELF):
        raise ValueError("linked map receipt does not PASS for the current 0.1.9 ELF")

    settings, flags = _settings()
    esptool = _tool("esptool")
    image_info = _run([esptool, "--chip", "esp8266", "image_info", str(IMAGE)])
    image_info_text = image_info.stdout.strip()
    if not re.search(r"Checksum: .*\(valid\)", image_info_text):
        raise ValueError("esptool image header/checksum validation did not pass")

    pio = _tool("pio")
    pio_version = _run([pio, "--version"]).stdout.strip()
    esptool_version = _run([esptool, "version"]).stdout.strip()
    if "6.2.0" not in pio_version or "4.14.0" not in esptool_version:
        raise ValueError("build receipt requires PlatformIO 6.2.0 and esptool 4.14.0")
    destination = binary_dir / ARTIFACT_NAME
    sums_path = binary_dir / "SHA256SUMS.txt"
    if (destination.exists() or sums_path.exists() or receipt_path.exists()) and not force:
        raise FileExistsError("build artifact, checksum list, or receipt already exists; use --force to replace")
    binary_dir.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(IMAGE, destination)
    digest = _sha256(destination)
    sums_path.write_text(f"{digest}  {ARTIFACT_NAME}\n", encoding="ascii", newline="\n")

    commit = _run(["git", "rev-parse", "HEAD"]).stdout.strip()
    tree = _run(["git", "rev-parse", "HEAD^{tree}"]).stdout.strip()
    source_status = _run(["git", "status", "--porcelain", "--",
                          SOURCE.relative_to(ROOT).as_posix(),
                          PLATFORMIO.relative_to(ROOT).as_posix()]).stdout.strip()
    receipt: dict[str, Any] = {
        "schema": "sdr8266-rawburst019-build-receipt/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "specimen": "rx-rawburst-raw32-prepare-go-0.1.9",
        "environment": ENVIRONMENT,
        "built_from_commit": commit,
        "built_from_tree": tree,
        "source_worktree_clean": not bool(source_status),
        "source_worktree_status": source_status,
        "source_file": SOURCE.relative_to(ROOT).as_posix(),
        "source_sha256": _canonical_sha256(SOURCE),
        "platformio_file": PLATFORMIO.relative_to(ROOT).as_posix(),
        "platformio_sha256": _canonical_sha256(PLATFORMIO),
        "settings": settings,
        "build_flags": flags,
        "platformio_core": pio_version,
        "esptool": esptool_version,
        "elf_file": ELF.relative_to(ROOT).as_posix(),
        "elf_sha256": _sha256(ELF),
        "linked_map_receipt_file": MAP_RECEIPT.relative_to(ROOT).as_posix(),
        "linked_map_receipt_sha256": _sha256(MAP_RECEIPT),
        "linked_map_result": map_receipt["result"],
        "image_info": image_info_text,
        "image_header_and_checksum": "PASS",
        "image_file": destination.relative_to(ROOT).as_posix(),
        "sha256_sums_file": sums_path.relative_to(ROOT).as_posix(),
        "bytes": destination.stat().st_size,
        "sha256": digest,
        "scope": "Pinned ESP8266 target build and linked layout only; not target execution or physical sample interpretation.",
    }
    temporary = receipt_path.with_name(receipt_path.name + ".tmp")
    temporary.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(receipt_path)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary-dir", type=Path, default=DEFAULT_BINARY_DIR)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        receipt = build_receipt(args.binary_dir, args.receipt, force=args.force)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
