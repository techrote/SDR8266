#!/usr/bin/env python3
"""Bind the isolated .2.3 image, source tree and linked-memory receipt."""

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
ENVIRONMENT = "rxrawreg160diag460800"
FIRMWARE_VERSION = "0.2.3-rawreg"
CPU_MHZ = 160
SERIAL_BAUD = 460800
EXPECTED_IMAGE_SHA256 = "E6B5AA74F455CA9056CB10F7FA791D1764F308C01B623780255752094C487E88"
TOOLCHAIN_PACKAGE = "toolchain-xtensa"
TOOLCHAIN_VERSION = "2.100300.220621"
TOOLCHAIN_BINARY_STEMS = (
    "xtensa-lx106-elf-g++",
    "xtensa-lx106-elf-gcc",
    "xtensa-lx106-elf-as",
    "xtensa-lx106-elf-ld",
    "xtensa-lx106-elf-ar",
    "xtensa-lx106-elf-objcopy",
)
PROJECT = Path("specimens/rx023")
PLATFORMIO_CONFIG = PROJECT / "platformio.ini"
SOURCE = PROJECT / "src/rawreg023_main.cpp"
ELF_RELATIVE = PROJECT / f".pio/build/{ENVIRONMENT}/firmware.elf"
BINARY_RELATIVE = PROJECT / f".pio/build/{ENVIRONMENT}/firmware.bin"
LEGACY_PLATFORMIO = Path("specimens/rx/platformio.ini")
LEGACY_SOURCE = Path("specimens/rx/src/rawreg_main.cpp")
SOURCE_PATHS = (
    PLATFORMIO_CONFIG.as_posix(),
    SOURCE.as_posix(),
    LEGACY_PLATFORMIO.as_posix(),
    LEGACY_SOURCE.as_posix(),
    "tools/qualify_iqest_raw_register_023_build.py",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _validate_pinned_image_sha256(image_sha256: str) -> None:
    if image_sha256.upper() != EXPECTED_IMAGE_SHA256:
        raise ValueError(
            "RX 0.2.3 candidate image differs from the prospectively pinned build"
        )


def _git_blob_sha256(relative: str) -> str:
    blob = subprocess.check_output(["git", "show", f"HEAD:{relative}"], cwd=ROOT)
    return hashlib.sha256(blob).hexdigest().upper()


def _toolchain_binary_names(platform: str | None = None) -> tuple[str, ...]:
    """Return PlatformIO Xtensa executable names for the current host OS."""
    platform = platform or sys.platform
    suffix = ".exe" if platform in {"win32", "cygwin"} else ""
    return tuple(f"{stem}{suffix}" for stem in TOOLCHAIN_BINARY_STEMS)


def _toolchain_identity(package_root: Path | None = None) -> dict[str, Any]:
    """Pin the installed compiler/linker executables used for the target build."""
    package_root = package_root or (
        Path.home() / ".platformio" / "packages" / TOOLCHAIN_PACKAGE
    )
    metadata_path = package_root / "package.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if (metadata.get("name") != TOOLCHAIN_PACKAGE
            or metadata.get("version") != TOOLCHAIN_VERSION):
        raise ValueError("installed ESP8266 Xtensa toolchain package is not the pinned version")
    bin_dir = package_root / "bin"
    hashes: dict[str, str] = {}
    binary_names = _toolchain_binary_names()
    for name in binary_names:
        path = bin_dir / name
        if not path.is_file():
            raise ValueError(f"pinned Xtensa toolchain executable is missing: {name}")
        hashes[name] = _sha256(path)
    compiler = bin_dir / binary_names[0]
    version_output = subprocess.check_output(
        [str(compiler), "--version"], text=True
    ).splitlines()
    if not version_output or "(GCC) 10.3.0" not in version_output[0]:
        raise ValueError("installed Xtensa compiler does not report the pinned GCC 10.3.0")
    return {
        "package": f"{TOOLCHAIN_PACKAGE}@{TOOLCHAIN_VERSION}",
        "compiler_version": version_output[0],
        "package_metadata_sha256": _sha256(metadata_path),
        "executable_sha256": hashes,
    }


def _validate_profile() -> dict[str, Any]:
    config = (ROOT / PLATFORMIO_CONFIG).read_text(encoding="utf-8")
    section = "[env:rxrawreg160diag460800]"
    if config.count(section) != 1:
        raise ValueError("isolated PlatformIO project is missing the unique .2.3 environment")
    required = (
        "build_src_filter = -<*> +<rawreg023_main.cpp>",
        "platform = espressif8266@4.2.1",
        "framework-arduinoespressif8266 @ 3.30102.0",
        "board = esp12e",
        "board_build.f_cpu = 160000000L",
        "board_build.f_flash = 40000000L",
        "board_build.flash_mode = dout",
        "upload_speed = 115200",
        "monitor_speed = 460800",
        '-D SDR_FIRMWARE_VERSION=\\"0.2.3-rawreg\\"',
        "-D SDR_SERIAL_BAUD=460800",
        "-D SDR_RX_RAW_REGISTER_CAPTURE=1",
        "-D SDR_RX_RAWREG_ACCEPT_CCOUNT=1",
        "-D SDR_RX_RAWREG_ACCEPT_ACK=1",
        "-D SDR_RX_RAWREG_LATENCY_DIAGNOSTICS=1",
    )
    missing = [entry for entry in required if entry not in config]
    if missing:
        raise ValueError(f"isolated .2.3 project is missing pinned settings: {missing}")

    legacy = (ROOT / LEGACY_PLATFORMIO).read_text(encoding="utf-8")
    legacy_accept = legacy[legacy.index("[env:rxrawreg160accept]"):]
    legacy_accept = legacy_accept.split("\n[env:", 1)[0]
    if ("build_src_filter = -<*> +<rawreg_main.cpp>" not in legacy_accept
            or "rawreg023_main.cpp" in legacy
            or "SDR_RX_RAWREG_LATENCY_DIAGNOSTICS" in legacy):
        raise ValueError("the frozen .2.2 project can select the .2.3 source or flags")
    if not (ROOT / SOURCE).is_file() or not (ROOT / ELF_RELATIVE).is_file():
        raise ValueError("isolated .2.3 source or ELF is missing")
    if not (ROOT / BINARY_RELATIVE).is_file():
        raise ValueError("isolated .2.3 firmware image is missing")
    return {
        "environment": ENVIRONMENT,
        "firmware_version": FIRMWARE_VERSION,
        "cpu_mhz": CPU_MHZ,
        "serial_baud": SERIAL_BAUD,
        "upload_baud": 115200,
        "platform": "espressif8266@4.2.1",
        "framework_package": "framework-arduinoespressif8266@3.30102.0",
        "board": "esp12e",
        "flash_mode": "dout",
        "source_filter": "-<*> +<rawreg023_main.cpp>",
    }


def _validate_target_elf(elf_path: Path) -> tuple[Path, str]:
    """Require the map-input ELF to be the exact isolated PlatformIO output."""
    expected = (ROOT / ELF_RELATIVE).resolve()
    candidate = elf_path.resolve()
    if candidate != expected:
        raise ValueError("supplied ELF path is not the isolated .2.3 PlatformIO ELF output")
    if not expected.is_file():
        raise ValueError("isolated .2.3 PlatformIO ELF output is missing")
    candidate_hash = _sha256(candidate)
    expected_hash = _sha256(expected)
    if candidate_hash != expected_hash:
        raise ValueError("supplied ELF hash differs from the isolated .2.3 build output")
    return expected, expected_hash


def qualify_build(elf_path: Path, binary_path: Path,
                  map_receipt_path: Path) -> dict[str, Any]:
    profile = _validate_profile()
    elf_path, elf_sha = _validate_target_elf(elf_path)
    binary_path = binary_path.resolve()
    map_receipt_path = map_receipt_path.resolve()
    built_binary = (ROOT / BINARY_RELATIVE).resolve()
    if not elf_path.is_file() or not binary_path.is_file():
        raise ValueError(".2.3 ELF or candidate image is missing")
    if _sha256(binary_path) != _sha256(built_binary):
        raise ValueError("candidate image differs from the isolated PlatformIO output")
    _validate_pinned_image_sha256(_sha256(binary_path))

    map_receipt = json.loads(map_receipt_path.read_text(encoding="utf-8"))
    from tools.qualify_iqest_raw_register_build import _validate_map_receipt

    _validate_map_receipt(map_receipt, elf_sha)
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True)
    if status.strip():
        raise ValueError(".2.3 build receipt requires a clean committed checkout")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                     text=True).strip()
    source_hashes = {relative: _git_blob_sha256(relative) for relative in SOURCE_PATHS}
    toolchain = _toolchain_identity()
    return {
        "schema": "sdr8266-iqest-raw-register-build-v1",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit_at_build": commit,
        **profile,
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
        "source_sha256": source_hashes,
        "toolchain": toolchain,
        "scope": (
            "Isolated .2.3 receive-only candidate build and linked layout only. "
            "No flash, target execution, physical capture, or RF output is established."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--map-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = qualify_build(args.elf, args.binary, args.map_receipt)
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
