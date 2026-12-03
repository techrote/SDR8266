#!/usr/bin/env python3
"""Build, map-check, and receipt the isolated executable RAW32 bank target."""

from __future__ import annotations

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
SPECIMEN = ROOT / "specimens" / "rawburst019bankruntime"
SOURCE = SPECIMEN / "src" / "main.cpp"
PLATFORMIO_FILE = SPECIMEN / "platformio.ini"
BASELINE_ENV = "rawburst019080raw32"
RUNTIME_ENV = "rawburst019bankruntime080raw32_bank32"
SYNC_RUNTIME_ENV = "rawburst019bankruntime080raw32_bank32_sync"
BUILD_ROOT = SPECIMEN / ".pio" / "build"
BASELINE_ELF = BUILD_ROOT / BASELINE_ENV / "firmware.elf"
RUNTIME_ELF = BUILD_ROOT / RUNTIME_ENV / "firmware.elf"
RUNTIME_BIN = BUILD_ROOT / RUNTIME_ENV / "firmware.bin"
SYNC_RUNTIME_ELF = BUILD_ROOT / SYNC_RUNTIME_ENV / "firmware.elf"
SYNC_RUNTIME_BIN = BUILD_ROOT / SYNC_RUNTIME_ENV / "firmware.bin"
PINNED_SPECIMEN = ROOT / "specimens" / "rawburst019"
TX021_PLAN = ROOT / "evidence" / "physical" / "tx021-source-state-20261201" / \
    "run-20261201T112958Z-AE1BF552D4F254B4" / "preregistration.json"
MAP_RECEIPT = ROOT / "evidence" / "build" / \
    "rawburst-bank-runtime-0.1.0-map-20261201.json"
BUILD_RECEIPT = ROOT / "evidence" / "build" / \
    "rawburst-bank-runtime-0.1.0-20261201.json"
ARTIFACT = ROOT / "dist" / "rawburst-bank32-0.1.0" / \
    "sdr8266-rawburst-bank32-0.1.0.bin"
ARTIFACT_SUMS = ARTIFACT.parent / "SHA256SUMS.txt"
QUALIFIER = ROOT / "tools" / "qualify_rawburst_bank_runtime.py"
BUILD_TOOL = Path(__file__).resolve()
SYNC_MAP_RECEIPT = ROOT / "evidence/build/rawburst-bank-runtime-0.1.1-map-20261201.json"
SYNC_BUILD_RECEIPT = ROOT / "evidence/build/rawburst-bank-runtime-0.1.1-20261201.json"
SYNC_ARTIFACT = ROOT / "dist/rawburst-bank32-0.1.1/sdr8266-rawburst-bank32-0.1.1.bin"
SYNC_ARTIFACT_SUMS = SYNC_ARTIFACT.parent / "SHA256SUMS.txt"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _file_sha256(path: Path) -> str:
    return _sha256(path.read_bytes())


def _normalized_sha256(path: Path) -> str:
    raw = path.read_text(encoding="utf-8")
    return _sha256(raw.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8"))


def _pinned_sources() -> dict[str, str]:
    expected = {
        "specimens/rawburst019/src/main.cpp":
            "21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D",
        "specimens/rawburst019/platformio.ini":
            "19C81B882268B3D255ABCF1CE70EE9BD1B4A1496142629152D61D8823064278F",
    }
    plan = json.loads(TX021_PLAN.read_text(encoding="utf-8"))
    planned = plan.get("implementation_file_sha256")
    if not isinstance(planned, dict):
        raise ValueError("frozen TX021 plan has no implementation source hashes")
    files = {
        "specimens/rawburst019/src/main.cpp": PINNED_SPECIMEN / "src" / "main.cpp",
        "specimens/rawburst019/platformio.ini": PINNED_SPECIMEN / "platformio.ini",
    }
    actual = {name: _file_sha256(path) for name, path in files.items()}
    for name, digest in expected.items():
        if planned.get(name, "").upper() != digest or actual[name] != digest:
            raise ValueError(f"TX021-pinned source/config is not byte-exact: {name}")
    return actual


def validate_target_settings(*, time_sync: bool = False) -> dict[str, Any]:
    config = configparser.ConfigParser(interpolation=None)
    config.read(PLATFORMIO_FILE, encoding="utf-8")
    environment = SYNC_RUNTIME_ENV if time_sync else RUNTIME_ENV
    section = f"env:{environment}"
    if section not in config:
        raise ValueError(f"missing PlatformIO runtime section {section}")
    values = config[section]
    flags = [item.strip() for item in values.get("build_flags", "").splitlines()
             if item.strip()]
    required = {
        "-D SDR_RAWBURST_CPU_MHZ=80",
        "-D SDR_SERIAL_BAUD=115200",
        "-D SDR_RAWBURST_ENABLE_RAW32=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO=1",
        "-D SDR_RAWBURST_BANK_LAYOUT_CANDIDATE=1",
        "-D SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_BANK=1",
    }
    if time_sync:
        required.update({
            "-D SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC=1",
            "-D SDR_RAWBURST_BANK_PERIOD_US=3000",
        })
    source = SOURCE.read_text(encoding="utf-8")
    markers = (
        "raw32BankPrepare", "raw32BankCaptureRow", "raw32BankMetadataCrc",
        "raw32BankPayloadCrc", "BANK ABORT", "kBankMaximumLatenessUs",
        "radio_off=1", "BANK32-0.1.1" if time_sync else "BANK32-0.1.0",
    )
    missing = [marker for marker in markers if marker not in source]
    if (values.get("platform") != "espressif8266@4.2.1" or
            values.get("board") != "esp12e" or values.get("framework") != "arduino" or
            values.get("board_build.f_cpu") != "80000000L" or
            values.get("board_build.f_flash") != "40000000L" or
            values.get("board_build.flash_mode") != "dout" or
            values.get("upload_speed") != "115200" or
            values.get("monitor_speed") != "115200" or
            "framework-arduinoespressif8266 @ 3.30102.0" not in
            values.get("platform_packages", "") or not required.issubset(flags) or missing):
        raise ValueError("runtime target settings/source markers differ from the bounded profile")
    if "TX START" in source or "txSend" in source or "transmitPacket" in source:
        raise ValueError("receive-only bank target unexpectedly includes a transmit path")
    return {
        "environment": environment,
        "baseline_environment": BASELINE_ENV,
        "platform": values.get("platform"),
        "framework_package": values.get("platform_packages", "").strip(),
        "board": values.get("board"),
        "cpu_hz": values.get("board_build.f_cpu"),
        "flash_hz": values.get("board_build.f_flash"),
        "flash_mode": values.get("board_build.flash_mode"),
        "serial_baud": values.get("monitor_speed"),
        "serial_format": "8N1",
        "reported_version": "BANK32-0.1.1" if time_sync else "BANK32-0.1.0",
        "bank_rows": 32,
        "samples_per_row": 64,
        "metadata_bytes": 640 if time_sync else 512,
        "first_row_us": 1000,
        "row_period_us": 3000 if time_sync else 2200,
        "maximum_start_lateness_us": 1000,
        "bounded_prepare_lease_ms": 1500,
        "receiver_lease_ms": 8000,
        "build_flags": flags,
        "transmit_path": "NOT-PRESENT",
        "raw32_bank_time_sync": time_sync,
        "startup_radio_state": "OFF; source inspection only",
    }


def _find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    suffix = ".exe" if sys.platform == "win32" else ""
    candidates = [
        ROOT / ".venv" / "Scripts" / f"{name}{suffix}",
        Path.home() / ".platformio" / "penv" / "Scripts" / f"{name}{suffix}",
        Path.home() / ".platformio" / "penv" / "bin" / name,
    ]
    if name.startswith("xtensa-lx106-elf-"):
        candidates.append(Path.home() / ".platformio" / "packages" /
                          "toolchain-xtensa" / "bin" / f"{name}{suffix}")
    result = next((path for path in candidates if path.is_file()), None)
    if result:
        return str(result)
    raise RuntimeError(f"could not find required executable: {name}")


def _run(command: list[str], *, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          check=True, timeout=timeout)


def _build(pio: str, environment: str, force: bool) -> subprocess.CompletedProcess[str]:
    if force:
        _run([pio, "run", "-d", str(SPECIMEN.relative_to(ROOT)), "-e", environment, "-t", "clean"])
    return _run([pio, "run", "-d", str(SPECIMEN.relative_to(ROOT)), "-e", environment])


def build_and_receipt(*, force: bool = False,
                      time_sync: bool = False) -> dict[str, Any]:
    pinned = _pinned_sources()
    settings = validate_target_settings(time_sync=time_sync)
    pio = _find_tool("pio")
    baseline_build = _build(pio, BASELINE_ENV, force)
    runtime_env = SYNC_RUNTIME_ENV if time_sync else RUNTIME_ENV
    runtime_elf = SYNC_RUNTIME_ELF if time_sync else RUNTIME_ELF
    runtime_bin = SYNC_RUNTIME_BIN if time_sync else RUNTIME_BIN
    map_receipt_path = SYNC_MAP_RECEIPT if time_sync else MAP_RECEIPT
    build_receipt_path = SYNC_BUILD_RECEIPT if time_sync else BUILD_RECEIPT
    artifact_path = SYNC_ARTIFACT if time_sync else ARTIFACT
    artifact_sums_path = SYNC_ARTIFACT_SUMS if time_sync else ARTIFACT_SUMS
    runtime_build = _build(pio, runtime_env, force)
    if not BASELINE_ELF.is_file() or not runtime_elf.is_file() or not runtime_bin.is_file():
        raise FileNotFoundError("expected baseline/runtime ELF or firmware image is missing")

    sys.path.insert(0, str(ROOT / "tools"))
    from qualify_rawburst_bank_runtime import inspect_runtime

    nm = _find_tool("xtensa-lx106-elf-nm")
    size_tool = _find_tool("xtensa-lx106-elf-size")
    map_receipt = inspect_runtime(
        runtime_elf, BASELINE_ELF, nm=nm, size_tool=size_tool,
        metadata_bytes=settings["metadata_bytes"])
    map_receipt_path.parent.mkdir(parents=True, exist_ok=True)
    map_receipt_path.write_text(json.dumps(map_receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    if map_receipt["result"] != "PASS":
        raise ValueError("runtime ELF static map failed: " + ", ".join(map_receipt["issues"]))

    # The pinned esptool package exposes a Python module consistently across
    # Windows and Linux; its console-script name differs between platforms.
    image_info = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                       "image_info", str(runtime_bin)])
    if not re.search(r"Checksum: .*\(valid\)", image_info.stdout):
        raise ValueError("esptool image checksum/header validation did not pass")

    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runtime_bin, artifact_path)
    artifact_sums_path.write_text(
        f"{_file_sha256(artifact_path)}  {artifact_path.name}\n",
        encoding="utf-8", newline="\n",
    )
    receipt = {
        "schema": "sdr8266-rawburst-bank-runtime-build/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "image_header_and_checksum": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "built_from_commit": _run(["git", "rev-parse", "HEAD"]).stdout.strip(),
        "built_from_tree": _run(["git", "rev-parse", "HEAD^{tree}"]).stdout.strip(),
        "pinned_tx021_source_hashes": pinned,
        "specimen": f"rawburst-bank-runtime-{'0.1.1' if time_sync else '0.1.0'}",
        "source_file": SOURCE.relative_to(ROOT).as_posix(),
        "source_sha256": _file_sha256(SOURCE),
        "source_sha256_normalized_lf": _normalized_sha256(SOURCE),
        "platformio_file": PLATFORMIO_FILE.relative_to(ROOT).as_posix(),
        "platformio_sha256": _file_sha256(PLATFORMIO_FILE),
        "platformio_sha256_normalized_lf": _normalized_sha256(PLATFORMIO_FILE),
        "build_tool_file": BUILD_TOOL.relative_to(ROOT).as_posix(),
        "build_tool_sha256": _file_sha256(BUILD_TOOL),
        "map_qualifier_file": QUALIFIER.relative_to(ROOT).as_posix(),
        "map_qualifier_sha256": _file_sha256(QUALIFIER),
        "settings": settings,
        "platformio_core": _run([pio, "--version"]).stdout.strip(),
        "baseline_elf_sha256": _file_sha256(BASELINE_ELF),
        "baseline_build_stdout_sha256": _sha256(baseline_build.stdout.encode("utf-8")),
        "runtime_build_stdout_sha256": _sha256(runtime_build.stdout.encode("utf-8")),
        "map_receipt_file": map_receipt_path.relative_to(ROOT).as_posix(),
        "map_receipt_sha256": _file_sha256(map_receipt_path),
        "map_result": map_receipt["result"],
        "target_elf_file": runtime_elf.relative_to(ROOT).as_posix(),
        "target_elf_sha256": _file_sha256(runtime_elf),
        "build_output_file": runtime_bin.relative_to(ROOT).as_posix(),
        "build_output_sha256": _file_sha256(runtime_bin),
        "artifact_file": artifact_path.relative_to(ROOT).as_posix(),
        "artifact_bytes": artifact_path.stat().st_size,
        "artifact_sha256": _file_sha256(artifact_path),
        "artifact_checksums_file": artifact_sums_path.relative_to(ROOT).as_posix(),
        "artifact_checksums_sha256": _file_sha256(artifact_sums_path),
        "esptool_image_info_sha256": _sha256(image_info.stdout.encode("utf-8")),
        "linked_sections": map_receipt["geometry_validation"]["sections"],
        "runtime_heap": "NOT-RUN; dynamic INFO heap_free and bank execution are required",
        "target_execution": "NOT-RUN",
        "physical_execution": "NOT-RUN",
        "scope": (
            "Target compilation and static SRAM placement for a bounded receive-only "
            "32x64 bank. Does not establish capture cadence, runtime heap, source association, "
            "RF timing, sample rate, carrier or absolute power."
        ),
    }
    build_receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="clean both isolated build environments before compiling")
    parser.add_argument("--time-sync", action="store_true",
                        help="build BANK32-0.1.1 with 3 ms rows and binary CPU-clock sync")
    args = parser.parse_args()
    try:
        receipt = build_and_receipt(force=args.force, time_sync=args.time_sync)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
