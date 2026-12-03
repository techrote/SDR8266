#!/usr/bin/env python3
"""Build and bind the isolated RAW32 target transport canary image."""

from __future__ import annotations

import argparse
import configparser
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "rawburst019canary"
ENVIRONMENT = "rawburst019canary080raw32"
SOURCE = SPECIMEN / "src" / "main.cpp"
CONFIG = SPECIMEN / "platformio.ini"
TOOLS = SPECIMEN / "tools" / "rawburst019canary_tool.py"
TESTS = SPECIMEN / "tests" / "test_rawburst019canary.py"
ORIGINAL_SOURCE = ROOT / "specimens" / "rawburst019" / "src" / "main.cpp"
ORIGINAL_SOURCE_SHA256 = "21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D"
MAP_TOOL = ROOT / "tools" / "qualify_rawburst_map.py"
BUILD_TOOL = Path(__file__).resolve()
BUILD_DIR = SPECIMEN / ".pio" / "build" / ENVIRONMENT
ELF = BUILD_DIR / "firmware.elf"
IMAGE = BUILD_DIR / "firmware.bin"
DIST_DIR = ROOT / "dist" / "rawburst019canary"
DIST_IMAGE = DIST_DIR / "sdr8266-rx-rawburst-0.1.9-canary.1.bin"
DIST_CHECKSUM = DIST_DIR / "sdr8266-rx-rawburst-0.1.9-canary.1.bin.sha256"
MAP_RECEIPT = SPECIMEN / "qualification-map.json"
RECEIPT = SPECIMEN / "qualification-build-receipt.json"
ROOT_TESTS = ROOT / "tests" / "test_rawburst019canary.py"
RUNNER_TESTS = ROOT / "tests" / "test_run_rawburst019canary.py"
BUILD_TESTS = ROOT / "tests" / "test_build_rawburst019canary_receipt.py"
RUNNER = ROOT / "tools" / "run_rawburst019canary.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def run(command: list[str], *, cwd: Path = ROOT, timeout: int = 180) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                            timeout=timeout)
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return result.stdout.strip()


def function_source(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for index in range(opening, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    raise ValueError(f"unclosed C++ function {signature}")


def find_pio(explicit: str | None = None) -> Path:
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
        if not candidate.is_file():
            raise FileNotFoundError(f"PlatformIO executable not found: {candidate}")
        return candidate
    preferred = ROOT.parent / ".venv" / "Scripts" / "pio.exe"
    if preferred.is_file():
        return preferred
    located = shutil.which("pio") or shutil.which("platformio")
    if not located:
        raise FileNotFoundError("PlatformIO CLI was not found; pass --pio")
    return Path(located).resolve()


def _toolchain_facts() -> dict[str, Any]:
    platform_dir = Path.home() / ".platformio" / "platforms" / "espressif8266"
    packages_dir = Path.home() / ".platformio" / "packages"
    platform_json = platform_dir / "platform.json"
    framework_json = packages_dir / "framework-arduinoespressif8266" / "package.json"
    toolchain_json = packages_dir / "toolchain-xtensa" / "package.json"
    compiler_candidates = [
        packages_dir / "toolchain-xtensa" / "bin" / "xtensa-lx106-elf-gcc.exe",
        packages_dir / "toolchain-xtensa" / "bin" / "xtensa-lx106-elf-gcc",
    ]
    compiler = next((path for path in compiler_candidates if path.is_file()), None)
    required_files = (platform_json, framework_json, toolchain_json)
    missing = [str(path) for path in required_files if not path.is_file()]
    if missing or compiler is None:
        raise FileNotFoundError("pinned PlatformIO package metadata is missing: " + ", ".join(missing))
    platform = json.loads(platform_json.read_text(encoding="utf-8"))
    framework = json.loads(framework_json.read_text(encoding="utf-8"))
    toolchain = json.loads(toolchain_json.read_text(encoding="utf-8"))
    return {
        "platform": {
            "name": platform.get("name"), "version": platform.get("version"),
            "package_json_sha256": sha256(platform_json),
        },
        "framework": {
            "name": framework.get("name"), "version": framework.get("version"),
            "package_json_sha256": sha256(framework_json),
        },
        "xtensa_toolchain": {
            "name": toolchain.get("name"), "version": toolchain.get("version"),
            "package_json_sha256": sha256(toolchain_json),
            "compiler_file": str(compiler), "compiler_sha256": sha256(compiler),
            "compiler_version": run([str(compiler), "--version"]).splitlines()[0],
        },
    }


def validate_source_config() -> dict[str, Any]:
    for path in (SOURCE, CONFIG, TOOLS, TESTS, ROOT_TESTS, RUNNER_TESTS, BUILD_TESTS, RUNNER,
                 ORIGINAL_SOURCE, MAP_TOOL, BUILD_TOOL):
        if not path.is_file():
            raise FileNotFoundError(f"required canary build input is missing: {path}")
    original_sha = sha256(ORIGINAL_SOURCE)
    if original_sha != ORIGINAL_SOURCE_SHA256:
        raise ValueError("pinned historical RAWBURST 0.1.9 source hash changed")
    serializer = function_source(SOURCE.read_text(encoding="utf-8"),
                                 "bool sendRaw32(uint16_t count)")
    historical_serializer = function_source(
        ORIGINAL_SOURCE.read_text(encoding="utf-8"), "bool sendRaw32(uint16_t count)")
    if serializer != historical_serializer:
        raise ValueError("copied RAW32 serializer differs from pinned historical source")

    config = configparser.ConfigParser(interpolation=None)
    config.read(CONFIG, encoding="utf-8")
    if config.get("platformio", "default_envs") != ENVIRONMENT:
        raise ValueError("canary default PlatformIO environment changed")
    if f"env:{ENVIRONMENT}" not in config:
        raise ValueError("canary PlatformIO environment is missing")
    values = config[f"env:{ENVIRONMENT}"]
    flags = [item.strip() for item in values.get("build_flags", "").splitlines() if item.strip()]
    version_flag = next((flag for flag in flags if "SDR_FIRMWARE_VERSION" in flag), "")
    if not re.search(r'0\.1\.9-canary\.1', version_flag):
        raise ValueError("firmware version is not pinned to 0.1.9-canary.1")
    required_flags = {
        "-D SDR_RAWBURST_ENABLE_RAW32=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO=1",
    }
    if (values.get("platform") != "espressif8266@4.2.1" or
            "framework-arduinoespressif8266 @ 3.30102.0" not in values.get("platform_packages", "") or
            values.get("board") != "esp12e" or values.get("board_build.f_cpu") != "80000000L" or
            values.get("board_build.f_flash") != "40000000L" or
            values.get("board_build.flash_mode") != "dout" or
            "-D SDR_SERIAL_BAUD=115200" not in flags or not required_flags.issubset(flags)):
        raise ValueError("canary target settings differ from its pinned ESP8266 RAW32 profile")
    source = SOURCE.read_text(encoding="utf-8")
    canary_start = source.index("bool handleRaw32Canary()")
    canary_end = source.index("\n}\n#endif", canary_start) + 2
    canary_body = source[canary_start:canary_end]
    off_call = canary_body.index("const bool offBefore = radioOff();")
    synth = canary_body.index("sdr8266_raw_saved_words[i] =")
    serializer_call = canary_body.index("sendRaw32(kCanaryCount)")
    if not off_call < synth < serializer_call:
        raise ValueError("CANARY must verify/reassert radio-off before synthesis and serializer output")
    for required in (
            "constexpr uint32_t kCanaryLow20 = 0x54321u;",
            "constexpr uint16_t kCanaryUpper12[] = {0x000u, 0x003u, 0x5aau, 0xa55u, 0xfffu};",
            "Serial.printf(\"CANARYEND count=%u crc32=%08lx radio_off=%u\\n\"",
            "handleRaw32Canary();"):
        if required not in source:
            raise ValueError(f"canary firmware is missing its fixed protocol marker: {required}")
    for forbidden in ("initializeReceiver(", "capture(", "sendCap20(", "TX ARM", "TX START"):
        if forbidden in canary_body:
            raise ValueError(f"CANARY source unexpectedly contains {forbidden!r}")
    if "return sendRaw32" in canary_body or "sendRaw32(uint16_t count)" not in source:
        raise ValueError("CANARY does not link to the compiled RAW32 serializer")
    return {
        "source_file": SOURCE.relative_to(ROOT).as_posix(),
        "source_sha256": sha256(SOURCE),
        "platformio_file": CONFIG.relative_to(ROOT).as_posix(),
        "platformio_sha256": sha256(CONFIG),
        "host_tool_file": TOOLS.relative_to(ROOT).as_posix(),
        "host_tool_sha256": sha256(TOOLS),
        "focused_tests_file": TESTS.relative_to(ROOT).as_posix(),
        "focused_tests_sha256": sha256(TESTS),
        "root_focused_tests_file": ROOT_TESTS.relative_to(ROOT).as_posix(),
        "root_focused_tests_sha256": sha256(ROOT_TESTS),
        "runner_tests_file": RUNNER_TESTS.relative_to(ROOT).as_posix(),
        "runner_tests_sha256": sha256(RUNNER_TESTS),
        "build_receipt_tests_file": BUILD_TESTS.relative_to(ROOT).as_posix(),
        "build_receipt_tests_sha256": sha256(BUILD_TESTS),
        "runner_file": RUNNER.relative_to(ROOT).as_posix(),
        "runner_sha256": sha256(RUNNER),
        "serializer_body_sha256": hashlib.sha256(serializer.encode("utf-8")).hexdigest().upper(),
        "historical_serializer_body_sha256": hashlib.sha256(
            historical_serializer.encode("utf-8")).hexdigest().upper(),
        "historical_rawburst019_source_file": ORIGINAL_SOURCE.relative_to(ROOT).as_posix(),
        "historical_rawburst019_source_sha256": original_sha,
        "map_qualifier_file": MAP_TOOL.relative_to(ROOT).as_posix(),
        "map_qualifier_sha256": sha256(MAP_TOOL),
        "build_receipt_tool_file": BUILD_TOOL.relative_to(ROOT).as_posix(),
        "build_receipt_tool_sha256": sha256(BUILD_TOOL),
        "settings": {
            "environment": ENVIRONMENT,
            "platform": values.get("platform"),
            "framework": values.get("platform_packages", "").strip(),
            "board": values.get("board"),
            "cpu_hz": values.get("board_build.f_cpu"),
            "serial_baud": 115200,
            "serial_format": "8N1",
            "flash_hz": values.get("board_build.f_flash"),
            "flash_mode": values.get("board_build.flash_mode"),
            "raw32_encoding": "raw32-le-u32",
            "canary_count": 5,
            "canary_low20": "0x54321",
            "canary_upper12": ["0x000", "0x003", "0x5AA", "0xA55", "0xFFF"],
            "transmit_path": "NOT-PRESENT",
            "capture_path_used_by_canary": False,
        },
        "build_flags": flags,
    }


def build_receipt(*, pio: Path | None = None, force: bool = False) -> dict[str, Any]:
    inputs = validate_source_config()
    pio = pio or find_pio()
    if not force and any(path.exists() for path in (MAP_RECEIPT, RECEIPT)):
        raise FileExistsError("canary map or receipt exists; pass --force to replace")
    run([str(pio), "run", "-d", str(SPECIMEN), "-t", "clean"], timeout=120)
    run([str(pio), "run", "-d", str(SPECIMEN)], timeout=240)
    for path in (ELF, IMAGE):
        if not path.is_file():
            raise FileNotFoundError(f"PlatformIO build did not produce {path}")

    map_result = run([
        sys.executable, str(MAP_TOOL), "--elf", str(ELF), "--output", str(MAP_RECEIPT)
    ], timeout=60)
    map_receipt = json.loads(MAP_RECEIPT.read_text(encoding="utf-8"))
    if (map_receipt.get("result") != "PASS" or map_receipt.get("elf_sha256") != sha256(ELF)):
        raise ValueError("RAW32 linked memory map gate failed or does not bind the built ELF")

    esptool_info = run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                        "image_info", str(IMAGE)], timeout=60)
    if not re.search(r"Checksum: .*\(valid\)", esptool_info):
        raise ValueError("ESP8266 image header/checksum validation did not pass")
    esptool_version = run([sys.executable, "-m", "esptool", "version"], timeout=30)
    if "4.14.0" not in esptool_version:
        raise ValueError("build receipt requires esptool 4.14.0")
    esptool_spec = importlib.util.find_spec("esptool")
    if esptool_spec is None or esptool_spec.origin is None:
        raise RuntimeError("esptool module path could not be resolved")
    esptool_module = Path(esptool_spec.origin).resolve()
    pio_version = run([str(pio), "--version"])
    toolchain = _toolchain_facts()

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    image_temp = DIST_IMAGE.with_name(DIST_IMAGE.name + ".tmp")
    shutil.copyfile(IMAGE, image_temp)
    image_temp.replace(DIST_IMAGE)
    image_sha256 = sha256(DIST_IMAGE)
    if image_sha256 != sha256(IMAGE):
        raise ValueError("durable dist image copy differs from the validated PlatformIO output")
    checksum_temp = DIST_CHECKSUM.with_name(DIST_CHECKSUM.name + ".tmp")
    checksum_temp.write_text(f"{image_sha256}  {DIST_IMAGE.name}\n",
                             encoding="ascii", newline="\n")
    checksum_temp.replace(DIST_CHECKSUM)

    commit = run(["git", "rev-parse", "HEAD"])
    tree = run(["git", "rev-parse", "HEAD^{tree}"])
    source_status_paths = (
        SOURCE, CONFIG, TOOLS, TESTS, ROOT_TESTS, RUNNER_TESTS, BUILD_TESTS, RUNNER,
        ORIGINAL_SOURCE, MAP_TOOL, BUILD_TOOL,
    )
    source_status = run([
        "git", "status", "--porcelain", "--",
        *(path.relative_to(ROOT).as_posix() for path in source_status_paths),
    ])
    receipt = {
        "schema": "sdr8266-rawburst019canary-build-receipt/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "specimen": "rawburst019canary-0.1.9-canary.1",
        "built_from_commit": commit,
        "built_from_tree": tree,
        "source_worktree_clean": not bool(source_status),
        "source_worktree_status": source_status,
        **inputs,
        "platformio_core": pio_version,
        "platformio_executable": str(pio),
        "platformio_executable_sha256": sha256(pio),
        "python_executable": sys.executable,
        "python_executable_sha256": sha256(Path(sys.executable)),
        "esptool_version": esptool_version,
        "esptool_module_file": str(esptool_module),
        "esptool_module_sha256": sha256(esptool_module),
        "toolchain": toolchain,
        "elf_file": ELF.relative_to(ROOT).as_posix(),
        "elf_sha256": sha256(ELF),
        "elf_bytes": ELF.stat().st_size,
        "image_file": DIST_IMAGE.relative_to(ROOT).as_posix(),
        "sha256": image_sha256,
        "bytes": DIST_IMAGE.stat().st_size,
        "durable_dist_artifact": True,
        "checksum_file": DIST_CHECKSUM.relative_to(ROOT).as_posix(),
        "checksum_file_sha256": sha256(DIST_CHECKSUM),
        "build_output_image_file": IMAGE.relative_to(ROOT).as_posix(),
        "build_output_image_sha256": sha256(IMAGE),
        "build_output_image_bytes": IMAGE.stat().st_size,
        "image_header_and_checksum": "PASS",
        "image_info": esptool_info,
        "linked_map_receipt_file": MAP_RECEIPT.relative_to(ROOT).as_posix(),
        "linked_map_receipt_sha256": sha256(MAP_RECEIPT),
        "linked_map_result": map_receipt.get("result"),
        "linked_map_elf_sha256": map_receipt.get("elf_sha256"),
        "map_gate_stdout": map_result,
        "commands": {
            "clean_build": ["pio", "run", "-d", "specimens/rawburst019canary", "-t", "clean"],
            "build": ["pio", "run", "-d", "specimens/rawburst019canary"],
            "linked_map": ["python", "tools/qualify_rawburst_map.py", "--elf",
                           _repo_relative(ELF), "--output", _repo_relative(MAP_RECEIPT)],
            "image_info": ["python", "-m", "esptool", "--chip", "esp8266",
                            "image_info", _repo_relative(IMAGE)],
        },
        "scope": (
            "Pinned ESP8266 build and linked memory-map gate only. The CANARY path emits "
            "synthetic words through the target serializer; no physical sample-field semantics are qualified."
        ),
    }
    temporary = RECEIPT.with_name(RECEIPT.name + ".tmp")
    temporary.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(RECEIPT)
    return receipt


def _repo_relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pio", help="PlatformIO executable (defaults to workspace .venv)")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = build_receipt(pio=find_pio(args.pio), force=args.force)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
