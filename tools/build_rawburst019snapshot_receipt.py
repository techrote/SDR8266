#!/usr/bin/env python3
"""Clean-build and durably receipt the RAWBURST 0.1.9 snapshot prototype.

This is an offline ESP8266 build and linked-layout qualification. It does not
open a serial port or operate hardware. The resulting image is pinned for a
later, separately authorized smoke run; the receipt makes no sample-semantic
or transient-memory-stability claim.
"""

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
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "rawburst019snapshot"
ENVIRONMENT = "rawburst019snapshot080raw32"
SOURCE = SPECIMEN / "src" / "main.cpp"
CONFIG = SPECIMEN / "platformio.ini"
UPSTREAM_SOURCE = ROOT / "specimens" / "rawburst019" / "src" / "main.cpp"
UPSTREAM_SOURCE_SHA256 = "21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D"
MAP_TOOL = ROOT / "tools" / "qualify_rawburst_map.py"
BUILD_TOOL = Path(__file__).resolve()

FIRMWARE_TESTS = ROOT / "tests" / "test_rawburst019snapshot.py"
PARSER = ROOT / "python" / "sdr8266" / "rawburst019snapshot.py"
PARSER_TESTS = ROOT / "tests" / "test_rawburst019snapshot_host.py"
SMOKE_RUNNER = ROOT / "tools" / "run_rawburst019snapshot_smoke.py"
SMOKE_RUNNER_TESTS = ROOT / "tests" / "test_rawburst019snapshot_smoke.py"
BUILD_TESTS = ROOT / "tests" / "test_build_rawburst019snapshot_receipt.py"
FOCUSED_TESTS = (
    "tests.test_rawburst019snapshot",
    "tests.test_rawburst019snapshot_host",
    "tests.test_rawburst019snapshot_smoke",
    "tests.test_build_rawburst019snapshot_receipt",
)

BUILD_DIR = SPECIMEN / ".pio" / "build" / ENVIRONMENT
ELF = BUILD_DIR / "firmware.elf"
IMAGE = BUILD_DIR / "firmware.bin"
MAP_RECEIPT = SPECIMEN / "qualification-map.json"
RECEIPT = SPECIMEN / "qualification-build-receipt.json"

DIST_DIR = ROOT / "dist" / "rawburst019snapshot"
ARTIFACT_NAME = "sdr8266-rx-rawburst-0.1.9-snapshot.1.bin"
DIST_IMAGE = DIST_DIR / ARTIFACT_NAME
DIST_CHECKSUM = DIST_DIR / f"{ARTIFACT_NAME}.sha256"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _repo_relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _write_bytes_durable(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        import os
        os.fsync(stream.fileno())
    temporary.replace(path)


def _write_json_durable(path: Path, value: dict[str, Any]) -> None:
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    _write_bytes_durable(path, data)


def run(command: list[str], *, cwd: Path = ROOT, timeout: int = 180) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                            timeout=timeout, check=False)
    output = "\n".join(part.strip() for part in (result.stdout, result.stderr) if part.strip())
    if result.returncode:
        raise RuntimeError(
            f"command failed ({result.returncode}): {' '.join(command)}\n{output}"
        )
    return output.strip()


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
    found = shutil.which("pio") or shutil.which("platformio")
    if not found:
        raise FileNotFoundError("PlatformIO CLI was not found; pass --pio")
    return Path(found).resolve()


def _toolchain_facts() -> dict[str, Any]:
    platform_dir = Path.home() / ".platformio" / "platforms" / "espressif8266"
    packages_dir = Path.home() / ".platformio" / "packages"
    platform_json = platform_dir / "platform.json"
    framework_json = packages_dir / "framework-arduinoespressif8266" / "package.json"
    toolchain_json = packages_dir / "toolchain-xtensa" / "package.json"
    compiler_candidates = (
        packages_dir / "toolchain-xtensa" / "bin" / "xtensa-lx106-elf-gcc.exe",
        packages_dir / "toolchain-xtensa" / "bin" / "xtensa-lx106-elf-gcc",
    )
    compiler = next((path for path in compiler_candidates if path.is_file()), None)
    missing = [str(path) for path in (platform_json, framework_json, toolchain_json)
               if not path.is_file()]
    if missing or compiler is None:
        raise FileNotFoundError("pinned PlatformIO package metadata is missing: " + ", ".join(missing))
    platform = json.loads(platform_json.read_text(encoding="utf-8"))
    framework = json.loads(framework_json.read_text(encoding="utf-8"))
    toolchain = json.loads(toolchain_json.read_text(encoding="utf-8"))
    return {
        "platform": {"name": platform.get("name"), "version": platform.get("version"),
                     "package_json_sha256": sha256(platform_json)},
        "framework": {"name": framework.get("name"), "version": framework.get("version"),
                      "package_json_sha256": sha256(framework_json)},
        "xtensa_toolchain": {
            "name": toolchain.get("name"), "version": toolchain.get("version"),
            "package_json_sha256": sha256(toolchain_json),
            "compiler_file": str(compiler), "compiler_sha256": sha256(compiler),
            "compiler_version": run([str(compiler), "--version"]).splitlines()[0],
        },
    }


def _read_config() -> tuple[configparser.ConfigParser, list[str]]:
    config = configparser.ConfigParser(interpolation=None)
    if not config.read(CONFIG, encoding="utf-8"):
        raise FileNotFoundError(f"snapshot PlatformIO config is missing: {CONFIG}")
    if config.get("platformio", "default_envs", fallback="") != ENVIRONMENT:
        raise ValueError("snapshot default PlatformIO environment changed")
    section = f"env:{ENVIRONMENT}"
    if section not in config:
        raise ValueError("pinned snapshot PlatformIO environment is missing")
    values = config[section]
    flags = [item.strip() for item in values.get("build_flags", "").splitlines()
             if item.strip()]
    return config, flags


def validate_source_config() -> dict[str, Any]:
    required_files = (
        SOURCE, CONFIG, UPSTREAM_SOURCE, MAP_TOOL, FIRMWARE_TESTS, PARSER,
        PARSER_TESTS, SMOKE_RUNNER, SMOKE_RUNNER_TESTS, BUILD_TESTS, BUILD_TOOL,
    )
    missing = [str(path) for path in required_files if not path.is_file()]
    if missing:
        raise FileNotFoundError("required snapshot build input is missing: " + ", ".join(missing))

    upstream_hash = sha256(UPSTREAM_SOURCE)
    if upstream_hash != UPSTREAM_SOURCE_SHA256:
        raise ValueError("pinned historical RAWBURST 0.1.9 upstream source hash changed")
    source_text = SOURCE.read_text(encoding="utf-8")
    upstream_text = UPSTREAM_SOURCE.read_text(encoding="utf-8")
    serializer = function_source(source_text, "bool sendRaw32(uint16_t count)")
    upstream_serializer = function_source(upstream_text, "bool sendRaw32(uint16_t count)")
    if serializer != upstream_serializer:
        raise ValueError("snapshot RAW32 serializer differs from the pinned upstream source")

    settings, flags = _read_config()
    values = settings[f"env:{ENVIRONMENT}"]
    version_flag = next((flag for flag in flags if "SDR_FIRMWARE_VERSION" in flag), "")
    required_flags = {
        "-D SDR_RAWBURST_CPU_MHZ=80",
        "-D SDR_SERIAL_BAUD=115200",
        "-D SDR_RAWBURST_ENABLE_RAW32=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO=1",
    }
    if (not re.search(r"0\.1\.9-snapshot\.1", version_flag) or
            values.get("platform") != "espressif8266@4.2.1" or
            values.get("framework") != "arduino" or
            "framework-arduinoespressif8266 @ 3.30102.0" not in
            values.get("platform_packages", "") or
            values.get("board") != "esp12e" or
            values.get("board_build.f_cpu") != "80000000L" or
            values.get("board_build.f_flash") != "40000000L" or
            values.get("board_build.flash_mode") != "dout" or
            values.get("upload_speed") != "115200" or
            values.get("monitor_speed") != "115200" or
            not required_flags.issubset(flags)):
        raise ValueError("snapshot target settings differ from the pinned ESP8266 RAW32 profile")

    capture_signature = "bool capture(uint16_t count, uint32_t commandReceivedCycles,"
    capture_body = function_source(source_text, capture_signature)
    source_pre = "lastCapture.sourcePreOff = compareSourcePrefix(count);"
    source_pre_offset = capture_body.find(source_pre)
    ordering = (
        source_pre,
        "lastCapture.savedCrcBeforeOff = savedWordsCrc32(count);",
        "lastCapture.radioOff = radioOff() ? 1u : 0u;",
        "lastCapture.savedCrcAfterOff = savedWordsCrc32(count);",
        "lastCapture.sourcePostOff = compareSourcePrefix(count);",
        "lastCapture.tailPostOff = compareSourceTail(count, marker);",
        "lastCapture.guardPostOff = compareCaptureGuard(sequence);",
    )
    offsets = [source_pre_offset]
    cursor = source_pre_offset + len(source_pre)
    for marker in ordering[1:]:
        found = capture_body.find(marker, cursor)
        offsets.append(found)
        if found >= 0:
            cursor = found + len(marker)
    if any(offset < 0 for offset in offsets) or offsets != sorted(offsets):
        raise ValueError("snapshot source scans no longer bracket verified radio-off in order")
    if "if (lastCapture.radioOff == 1u)" not in capture_body:
        raise ValueError("post-off snapshot scans must run only after verified radio-off")
    if "return lastCapture.error == CaptureError::None && lastCapture.radioOff == 1u;" not in capture_body:
        raise ValueError("capture return must retain the original acquisition and radio-off gates")
    for marker in (
            "struct MemoryScan", "savedCrcStable",
            "void printSnapshotDiagnostics()", "source_pre_words=%lu",
            "source_post_words=%lu", "tail_post_words=%lu", "guard_post_words=%lu",
            "printSnapshotDiagnostics();", "RAW32END seq=%lu nonce=%08lX"):
        if marker not in source_text:
            raise ValueError(f"snapshot firmware is missing its diagnostic protocol marker: {marker}")
    if "uint32_t sdr8266_raw_saved_words[kMaxSamples];" not in source_text:
        raise ValueError("snapshot source no longer declares its pinned saved-copy buffer")

    inputs: dict[str, Any] = {
        "source_file": _repo_relative(SOURCE), "source_sha256": sha256(SOURCE),
        "platformio_file": _repo_relative(CONFIG), "platformio_sha256": sha256(CONFIG),
        "upstream_rawburst019_source_file": _repo_relative(UPSTREAM_SOURCE),
        "upstream_rawburst019_source_sha256": upstream_hash,
        "raw32_serializer_sha256": hashlib.sha256(serializer.encode("utf-8")).hexdigest().upper(),
        "upstream_raw32_serializer_sha256": hashlib.sha256(
            upstream_serializer.encode("utf-8")).hexdigest().upper(),
        "map_qualifier_file": _repo_relative(MAP_TOOL),
        "map_qualifier_sha256": sha256(MAP_TOOL),
        "firmware_focused_test_file": _repo_relative(FIRMWARE_TESTS),
        "firmware_focused_test_sha256": sha256(FIRMWARE_TESTS),
        "host_parser_file": _repo_relative(PARSER),
        "host_parser_sha256": sha256(PARSER),
        "host_parser_test_file": _repo_relative(PARSER_TESTS),
        "host_parser_test_sha256": sha256(PARSER_TESTS),
        "smoke_runner_file": _repo_relative(SMOKE_RUNNER),
        "smoke_runner_test_file": _repo_relative(SMOKE_RUNNER_TESTS),
        "smoke_runner_test_sha256": sha256(SMOKE_RUNNER_TESTS),
        "build_receipt_test_file": _repo_relative(BUILD_TESTS),
        "build_receipt_test_sha256": sha256(BUILD_TESTS),
        "build_receipt_tool_file": _repo_relative(BUILD_TOOL),
        "build_receipt_tool_sha256": sha256(BUILD_TOOL),
        "settings": {
            "environment": ENVIRONMENT,
            "platform": values.get("platform"),
            "framework": values.get("platform_packages", "").strip(),
            "board": values.get("board"),
            "cpu_hz": values.get("board_build.f_cpu"),
            "serial_baud": 115200, "serial_format": "8N1",
            "flash_hz": values.get("board_build.f_flash"),
            "flash_mode": values.get("board_build.flash_mode"),
            "firmware_version": "0.1.9-snapshot.1",
            "raw32_encoding": "raw32-le-u32",
            "raw32_prepare_go": True,
            "prefill_patterns": ["5AA", "A55"],
            "snapshot_diagnostics": [
                "source_pre_off", "saved_copy_crc_before_after_radio_off",
                "source_post_off", "unused_tail_post_off", "guard_post_off",
            ],
            "transmit_path_used": False,
        },
        "build_flags": flags,
    }
    return inputs


def _same_map_qualification(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """Compare stable linked-map results across hosts.

    Linux and Windows linkers can emit different ELF container bytes while
    producing the same ESP image and linked addresses/symbol sizes. Each fresh
    map is independently bound to its local ELF before this comparison; the
    retained Windows receipt remains pinned for the physical runner.
    """
    volatile_fields = {"created_utc", "elf_sha256"}
    normalized_left = {key: value for key, value in left.items()
                       if key not in volatile_fields}
    normalized_right = {key: value for key, value in right.items()
                        if key not in volatile_fields}
    return normalized_left == normalized_right


def _map_qualification_differences(
    left: dict[str, Any], right: dict[str, Any],
) -> list[str]:
    volatile_fields = {"created_utc", "elf_sha256"}
    keys = (set(left) | set(right)) - volatile_fields
    return sorted(key for key in keys if left.get(key) != right.get(key))


def _pinned_tool_versions(pio_version: str, esptool_version: str,
                          facts: dict[str, Any]) -> None:
    if not re.search(r"(?:^|[^0-9.])6\.2\.0(?:$|[^0-9.])", pio_version):
        raise ValueError("build receipt requires PlatformIO Core 6.2.0")
    if not re.search(r"(?:^|[^0-9.])4\.14\.0(?:$|[^0-9.])", esptool_version):
        raise ValueError("build receipt requires esptool 4.14.0")
    platform = facts.get("platform", {}).get("version")
    framework = facts.get("framework", {}).get("version")
    toolchain = facts.get("xtensa_toolchain", {}).get("version")
    if (platform != "4.2.1" or framework != "3.30102.0" or
            toolchain != "2.100300.220621"):
        raise ValueError(
            "installed PlatformIO platform/framework/xtensa toolchain differs from pinned versions"
        )


def build_receipt(*, pio: Path | None = None, force: bool = False) -> dict[str, Any]:
    inputs = validate_source_config()
    pio = pio or find_pio()
    outputs = (DIST_IMAGE, DIST_CHECKSUM, RECEIPT)
    if not force and any(path.exists() for path in outputs):
        raise FileExistsError("snapshot dist image, checksum, or build receipt exists; pass --force to replace")

    focused_test_command = [sys.executable, "-m", "unittest", "-v", *FOCUSED_TESTS]
    focused_test_output = run(focused_test_command, timeout=300)

    run([str(pio), "run", "-d", str(SPECIMEN), "-t", "clean"], timeout=120)
    run([str(pio), "run", "-d", str(SPECIMEN)], timeout=300)
    for path in (ELF, IMAGE):
        if not path.is_file():
            raise FileNotFoundError(f"PlatformIO build did not produce {path}")

    # Run the map qualifier against a temporary output so the existing exact
    # map receipt remains byte-stable for the smoke runner's artifact pin.
    with tempfile.TemporaryDirectory(prefix="sdr8266-snapshot-map-") as temp_dir:
        fresh_map_path = Path(temp_dir) / "fresh-qualification-map.json"
        map_stdout = run([
            sys.executable, str(MAP_TOOL), "--elf", _repo_relative(ELF),
            "--output", str(fresh_map_path),
        ], timeout=60)
        fresh_map = json.loads(fresh_map_path.read_text(encoding="utf-8"))
        if (fresh_map.get("result") != "PASS" or
                fresh_map.get("elf_sha256") != sha256(ELF)):
            raise ValueError("fresh linked map gate failed or did not bind the built ELF")
        if MAP_RECEIPT.exists():
            retained_map = json.loads(MAP_RECEIPT.read_text(encoding="utf-8"))
            if (retained_map.get("result") != "PASS" or
                    not _same_map_qualification(fresh_map, retained_map)):
                differences = _map_qualification_differences(fresh_map, retained_map)
                raise ValueError(
                    "retained qualification-map.json differs from the fresh gate; "
                    "refusing to change the smoke runner's pinned map artifact; "
                    f"structural fields differ: {differences}"
                )
        else:
            MAP_RECEIPT.parent.mkdir(parents=True, exist_ok=True)
            _write_json_durable(MAP_RECEIPT, fresh_map)
            retained_map = fresh_map
        fresh_map_sha256 = sha256(fresh_map_path)

    esptool_info = run([
        sys.executable, "-m", "esptool", "--chip", "esp8266", "image_info", str(IMAGE)
    ], timeout=60)
    if not re.search(r"Checksum: .*\(valid\)", esptool_info):
        raise ValueError("ESP8266 image header/checksum validation did not pass")
    esptool_version = run([sys.executable, "-m", "esptool", "version"], timeout=30)
    esptool_spec = importlib.util.find_spec("esptool")
    if esptool_spec is None or esptool_spec.origin is None:
        raise RuntimeError("esptool module path could not be resolved")
    esptool_module = Path(esptool_spec.origin).resolve()
    pio_version = run([str(pio), "--version"], timeout=30)
    toolchain = _toolchain_facts()
    _pinned_tool_versions(pio_version, esptool_version, toolchain)

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    image_sha256 = sha256(IMAGE)
    _write_bytes_durable(DIST_IMAGE, IMAGE.read_bytes())
    if DIST_IMAGE.stat().st_size != IMAGE.stat().st_size or sha256(DIST_IMAGE) != image_sha256:
        raise ValueError("durable dist image copy differs from the validated PlatformIO output")
    checksum_text = f"{image_sha256}  {DIST_IMAGE.name}\n".encode("ascii")
    _write_bytes_durable(DIST_CHECKSUM, checksum_text)
    if DIST_CHECKSUM.read_text(encoding="ascii") != checksum_text.decode("ascii"):
        raise ValueError("durable snapshot checksum sidecar did not read back exactly")

    commit = run(["git", "rev-parse", "HEAD"])
    tree = run(["git", "rev-parse", "HEAD^{tree}"])
    source_paths = (
        SOURCE, CONFIG, UPSTREAM_SOURCE, MAP_TOOL, FIRMWARE_TESTS, PARSER,
        PARSER_TESTS, SMOKE_RUNNER_TESTS, BUILD_TESTS, BUILD_TOOL,
    )
    source_status = run([
        "git", "status", "--porcelain", "--",
        *(_repo_relative(path) for path in source_paths),
    ])
    receipt: dict[str, Any] = {
        "schema": "sdr8266-rawburst019snapshot-build-receipt/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "specimen": "rawburst019snapshot-0.1.9-snapshot.1",
        "built_from_commit": commit,
        "built_from_tree": tree,
        "source_worktree_clean": not bool(source_status),
        "source_worktree_status": source_status,
        **inputs,
        "focused_tests": {
            "result": "PASS", "modules": list(FOCUSED_TESTS),
            "command": focused_test_command, "output": focused_test_output,
        },
        "platformio_core": pio_version,
        "platformio_executable": str(pio.resolve()),
        "platformio_executable_sha256": sha256(pio),
        "python_executable": sys.executable,
        "python_executable_sha256": sha256(Path(sys.executable)),
        "esptool_version": esptool_version,
        "esptool_module_file": str(esptool_module),
        "esptool_module_sha256": sha256(esptool_module),
        "toolchain": toolchain,
        "elf_file": _repo_relative(ELF),
        "elf_sha256": sha256(ELF),
        "elf_bytes": ELF.stat().st_size,
        "image_file": _repo_relative(DIST_IMAGE),
        "sha256": image_sha256,
        "bytes": DIST_IMAGE.stat().st_size,
        "durable_dist_artifact": True,
        "checksum_file": _repo_relative(DIST_CHECKSUM),
        "checksum_file_sha256": sha256(DIST_CHECKSUM),
        "checksum_sidecar_text": DIST_CHECKSUM.read_text(encoding="ascii").strip(),
        "build_output_image_file": _repo_relative(IMAGE),
        "build_output_image_sha256": sha256(IMAGE),
        "build_output_image_bytes": IMAGE.stat().st_size,
        "image_header_and_checksum": "PASS",
        "image_info": esptool_info,
        "linked_map_receipt_file": _repo_relative(MAP_RECEIPT),
        "linked_map_receipt_sha256": sha256(MAP_RECEIPT),
        "linked_map_result": retained_map.get("result"),
        "linked_map_elf_sha256": retained_map.get("elf_sha256"),
        "fresh_map_gate_elf_sha256": fresh_map.get("elf_sha256"),
        "fresh_map_gate_output_sha256": fresh_map_sha256,
        "fresh_map_gate_stdout": map_stdout,
        "commands": {
            "focused_tests": focused_test_command,
            "clean_build": ["pio", "run", "-d", _repo_relative(SPECIMEN), "-t", "clean"],
            "build": ["pio", "run", "-d", _repo_relative(SPECIMEN)],
            "linked_map": ["python", _repo_relative(MAP_TOOL), "--elf",
                           _repo_relative(ELF), "--output", "<temporary map receipt>"],
            "image_info": ["python", "-m", "esptool", "--chip", "esp8266",
                           "image_info", _repo_relative(IMAGE)],
        },
        "scope": (
            "Pinned offline ESP8266 firmware build, focused host tests, ESP image checksum, "
            "linked-memory-map gate, and durable image copy only. No hardware was operated. "
            "The snapshot diagnostics report read-point comparisons and do not establish "
            "sample semantics or exclude transient changes that later revert."
        ),
    }
    _write_json_durable(RECEIPT, receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pio", help="PlatformIO executable (defaults to workspace .venv)")
    parser.add_argument("--force", action="store_true",
                        help="replace an existing dist image/checksum or build receipt")
    args = parser.parse_args(argv)
    try:
        result = build_receipt(pio=find_pio(args.pio), force=args.force)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
