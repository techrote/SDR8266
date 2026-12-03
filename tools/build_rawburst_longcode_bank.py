#!/usr/bin/env python3
"""Build and statically qualify the isolated 100 ms RAW32 long-code bank."""

from __future__ import annotations

import configparser
from collections import Counter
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
SPECIMEN = ROOT / "specimens/rawburst019longcodebankruntime"
SOURCE = SPECIMEN / "src/main.cpp"
PLATFORMIO_FILE = SPECIMEN / "platformio.ini"
ENVIRONMENT = "rawburst019bankruntime080raw32_bank32_longcode"
BASELINE_ENVIRONMENT = "rawburst019080raw32"
METADATA_SYMBOL = "sdr8266_zz_bank_candidate_metadata"
BUILD_ROOT = SPECIMEN / ".pio/build"
TARGET_ELF = BUILD_ROOT / ENVIRONMENT / "firmware.elf"
TARGET_BIN = BUILD_ROOT / ENVIRONMENT / "firmware.bin"
BASELINE_ELF = BUILD_ROOT / BASELINE_ENVIRONMENT / "firmware.elf"
MAP_RECEIPT = ROOT / "evidence/build/rawburst-bank-runtime-0.1.2-map-20261202.json"
BUILD_RECEIPT = ROOT / "evidence/build/rawburst-bank-runtime-0.1.2-20261202.json"
ARTIFACT = ROOT / "dist/rawburst-bank32-0.1.2/sdr8266-rawburst-bank32-0.1.2.bin"
CHECKSUMS = ARTIFACT.parent / "SHA256SUMS.txt"
BSS_SYMBOL_RE = re.compile(
    r"^([0-9A-Fa-f]+)\s+([0-9A-Fa-f]+)\s+([bB])\s+(\S+)$")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _sha256_lf(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return _sha256_bytes(text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8"))


def _find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    suffix = ".exe" if sys.platform == "win32" else ""
    candidates = [
        ROOT / ".venv/Scripts" / f"{name}{suffix}",
        Path.home() / ".platformio/penv/Scripts" / f"{name}{suffix}",
        Path.home() / ".platformio/penv/bin" / name,
    ]
    if name.startswith("xtensa-lx106-elf-"):
        candidates.append(Path.home() / ".platformio/packages/toolchain-xtensa/bin"
                          / f"{name}{suffix}")
    result = next((path for path in candidates if path.is_file()), None)
    if result:
        return str(result)
    raise RuntimeError(f"could not find required executable: {name}")


def _run(command: list[str], *, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          check=True, timeout=timeout)


def _pinned_source_hashes() -> dict[str, str]:
    # Reuse the old build tool's read-only check of the immutable TX021 source pins.
    sys.path.insert(0, str(ROOT / "tools"))
    from build_rawburst_bank_runtime import _pinned_sources
    return _pinned_sources()


def _bss_symbols(nm_output: str) -> Counter[tuple[str, str, int]]:
    """Return the allocated BSS symbols and sizes from `nm -S -n` output."""
    symbols: Counter[tuple[str, str, int]] = Counter()
    for line in nm_output.splitlines():
        match = BSS_SYMBOL_RE.fullmatch(line.strip())
        if match:
            _address, size, symbol_type, name = match.groups()
            symbols[(symbol_type, name, int(size, 16))] += 1
    return symbols


def validate_metadata_only_bss_delta(
    baseline_nm: str,
    target_nm: str,
    *,
    metadata_bytes: int,
) -> dict[str, Any]:
    """Prove that metadata is the only BSS allocation added to the target.

    Section-size deltas can differ from a symbol's exact size by a few bytes
    when the linker changes inter-section alignment. This check compares all
    allocated BSS symbols by name, type, and size and requires precisely the
    declared metadata array as the sole addition, with no removals.
    """
    baseline = _bss_symbols(baseline_nm)
    target = _bss_symbols(target_nm)
    added = target - baseline
    removed = baseline - target
    expected = ("B", METADATA_SYMBOL, metadata_bytes)
    result = "PASS" if added == Counter({expected: 1}) and not removed else "FAIL"
    render = lambda items: [
        {"type": kind, "name": name, "bytes": size, "count": count}
        for (kind, name, size), count in sorted(items.items())
    ]
    return {
        "result": result,
        "method": "nm_allocated_bss_symbol_delta",
        "expected_only_addition": {
            "type": expected[0],
            "name": expected[1],
            "bytes": expected[2],
        },
        "added_symbols": render(added),
        "removed_symbols": render(removed),
        "baseline_bss_symbol_count": sum(baseline.values()),
        "target_bss_symbol_count": sum(target.values()),
    }


def validate_target_settings() -> dict[str, Any]:
    config = configparser.ConfigParser(interpolation=None)
    config.read(PLATFORMIO_FILE, encoding="utf-8")
    section = f"env:{ENVIRONMENT}"
    if section not in config:
        raise ValueError(f"missing PlatformIO section {section}")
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
        "-D SDR_RAWBURST_ENABLE_RAW32_TIME_SYNC=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_LONGCODE=1",
        "-D SDR_RAWBURST_BANK_PERIOD_US=100000",
    }
    markers = (
        "raw32BankPrepare", "raw32BankCaptureRow", "raw32BankMetadataCrc",
        "raw32BankPayloadCrc", "BANK ABORT", "kBankMaximumLatenessUs",
        "BANK32-0.1.2", "raw32_bank_longcode_profile",
    )
    source = SOURCE.read_text(encoding="utf-8")
    missing = [marker for marker in markers if marker not in source]
    if (values.get("platform") != "espressif8266@4.2.1" or
            values.get("board") != "esp12e" or
            values.get("framework") != "arduino" or
            values.get("board_build.f_cpu") != "80000000L" or
            values.get("board_build.f_flash") != "40000000L" or
            values.get("board_build.flash_mode") != "dout" or
            values.get("upload_speed") != "115200" or
            values.get("monitor_speed") != "115200" or
            "framework-arduinoespressif8266 @ 3.30102.0" not in
            values.get("platform_packages", "") or
            not required.issubset(flags) or missing):
        raise ValueError("long-code runtime build flags/source markers differ from profile")
    if "TX START" in source or "txSend" in source or "transmitPacket" in source:
        raise ValueError("receive-only target unexpectedly includes a transmit path")
    return {
        "environment": ENVIRONMENT,
        "baseline_environment": BASELINE_ENVIRONMENT,
        "platform": values.get("platform"),
        "framework_package": values.get("platform_packages", "").strip(),
        "board": values.get("board"),
        "cpu_hz": values.get("board_build.f_cpu"),
        "flash_hz": values.get("board_build.f_flash"),
        "flash_mode": values.get("board_build.flash_mode"),
        "serial_baud": values.get("monitor_speed"),
        "serial_format": "8N1",
        "reported_version": "BANK32-0.1.2",
        "bank_rows": 32,
        "samples_per_row": 64,
        "metadata_bytes": 640,
        "first_row_us": 1000,
        "row_period_us": 100000,
        "row_schedule_span_us": 3_100_000,
        "maximum_start_lateness_us": 1000,
        "bounded_prepare_lease_ms": 1500,
        "receiver_lease_ms": 8000,
        "fixed_pilot_duration_ms": 3100,
        "build_flags": flags,
        "transmit_path": "NOT-PRESENT",
        "raw32_bank_time_sync": True,
        "raw32_bank_longcode_profile": True,
        "startup_radio_state": "OFF; source inspection only",
    }


def _build(pio: str, environment: str, force: bool) -> subprocess.CompletedProcess[str]:
    command = [pio, "run", "-d", SPECIMEN.relative_to(ROOT).as_posix(),
               "-e", environment]
    if force:
        _run(command + ["-t", "clean"])
    return _run(command)


def build_and_receipt(*, force: bool = False) -> dict[str, Any]:
    pins = _pinned_source_hashes()
    settings = validate_target_settings()
    pio = _find_tool("pio")
    baseline_build = _build(pio, BASELINE_ENVIRONMENT, force)
    target_build = _build(pio, ENVIRONMENT, force)
    if not BASELINE_ELF.is_file() or not TARGET_ELF.is_file() or not TARGET_BIN.is_file():
        raise FileNotFoundError("expected long-code baseline/runtime ELF or image is missing")

    sys.path.insert(0, str(ROOT / "tools"))
    from qualify_rawburst_bank_runtime import inspect_runtime
    map_result = inspect_runtime(
        TARGET_ELF, BASELINE_ELF,
        nm=_find_tool("xtensa-lx106-elf-nm"),
        size_tool=_find_tool("xtensa-lx106-elf-size"),
        metadata_bytes=settings["metadata_bytes"],
    )
    nm = _find_tool("xtensa-lx106-elf-nm")
    bss_delta = validate_metadata_only_bss_delta(
        subprocess.check_output([nm, "-S", "-n", str(BASELINE_ELF)], text=True),
        subprocess.check_output([nm, "-S", "-n", str(TARGET_ELF)], text=True),
        metadata_bytes=settings["metadata_bytes"],
    )
    geometry = map_result["geometry_validation"]
    geometry["bss_symbol_delta_validation"] = bss_delta
    checks = geometry["checks"]
    strict_section_delta = checks.pop("bss_growth_is_metadata_only")
    geometry["bss_section_delta_equals_metadata_bytes"] = strict_section_delta
    non_delta_checks_pass = all(checks.values())
    checks["bss_growth_is_metadata_only"] = (
        bss_delta["result"] == "PASS" and non_delta_checks_pass
    )
    geometry["issues"] = [name for name, passed in checks.items() if not passed]
    geometry["result"] = "PASS" if not geometry["issues"] else "FAIL"
    geometry["bss_section_delta_bytes"] = geometry["bss_growth_bytes"]
    geometry["bss_section_delta_difference_from_metadata_bytes"] = (
        geometry["bss_growth_bytes"] - settings["metadata_bytes"]
    )
    retained_issues = [
        issue for issue in map_result["issues"]
        if issue != "bss_growth_is_metadata_only"
    ]
    map_result["issues"] = list(dict.fromkeys(geometry["issues"] + retained_issues))
    map_result["result"] = "PASS" if not map_result["issues"] else "FAIL"
    MAP_RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    MAP_RECEIPT.write_text(json.dumps(map_result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    if map_result["result"] != "PASS":
        raise ValueError("long-code runtime static map failed: " +
                         ", ".join(map_result["issues"]))

    image_info = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                       "image_info", str(TARGET_BIN)])
    if not re.search(r"Checksum: .*\(valid\)", image_info.stdout):
        raise ValueError("esptool image checksum/header validation did not pass")
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(TARGET_BIN, ARTIFACT)
    CHECKSUMS.write_text(f"{_sha256_file(ARTIFACT)}  {ARTIFACT.name}\n",
                         encoding="utf-8", newline="\n")

    receipt = {
        "schema": "sdr8266-rawburst-longcode-bank-build/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "image_header_and_checksum": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "built_from_commit": _run(["git", "rev-parse", "HEAD"]).stdout.strip(),
        "pinned_tx021_source_hashes": pins,
        "specimen": "rawburst-bank-runtime-0.1.2",
        "source_file": SOURCE.relative_to(ROOT).as_posix(),
        "source_sha256": _sha256_file(SOURCE),
        "source_sha256_normalized_lf": _sha256_lf(SOURCE),
        "platformio_file": PLATFORMIO_FILE.relative_to(ROOT).as_posix(),
        "platformio_sha256": _sha256_file(PLATFORMIO_FILE),
        "platformio_sha256_normalized_lf": _sha256_lf(PLATFORMIO_FILE),
        "build_tool_file": Path(__file__).resolve().relative_to(ROOT).as_posix(),
        "build_tool_sha256": _sha256_file(Path(__file__).resolve()),
        "settings": settings,
        "platformio_core": _run([pio, "--version"]).stdout.strip(),
        "baseline_elf_sha256": _sha256_file(BASELINE_ELF),
        "baseline_build_stdout_sha256": _sha256_bytes(baseline_build.stdout.encode("utf-8")),
        "runtime_build_stdout_sha256": _sha256_bytes(target_build.stdout.encode("utf-8")),
        "map_receipt_file": MAP_RECEIPT.relative_to(ROOT).as_posix(),
        "map_receipt_sha256": _sha256_file(MAP_RECEIPT),
        "map_result": map_result["result"],
        "target_elf_file": TARGET_ELF.relative_to(ROOT).as_posix(),
        "target_elf_sha256": _sha256_file(TARGET_ELF),
        "build_output_file": TARGET_BIN.relative_to(ROOT).as_posix(),
        "build_output_sha256": _sha256_file(TARGET_BIN),
        "artifact_file": ARTIFACT.relative_to(ROOT).as_posix(),
        "artifact_bytes": ARTIFACT.stat().st_size,
        "artifact_sha256": _sha256_file(ARTIFACT),
        "artifact_checksums_file": CHECKSUMS.relative_to(ROOT).as_posix(),
        "artifact_checksums_sha256": _sha256_file(CHECKSUMS),
        "esptool_image_info_sha256": _sha256_bytes(image_info.stdout.encode("utf-8")),
        "linked_sections": map_result["geometry_validation"]["sections"],
        "runtime_heap": "NOT-RUN; fresh target INFO and cadence smoke required",
        "target_execution": "NOT-RUN",
        "physical_execution": "NOT-RUN",
        "scope": (
            "Static build and SRAM placement for a receive-only 32x64 bank at 100 ms row spacing. "
            "It does not establish target cadence, long-code recovery, sample/RF time, or power."
        ),
    }
    BUILD_RECEIPT.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="clean the baseline and long-code build environments")
    args = parser.parse_args()
    try:
        receipt = build_and_receipt(force=args.force)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
