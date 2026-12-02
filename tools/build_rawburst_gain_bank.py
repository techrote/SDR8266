#!/usr/bin/env python3
"""Build and statically qualify the isolated BANK32 gain-step receiver."""

from __future__ import annotations

from collections import Counter
import configparser
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens/rawburst019gainstep"
SOURCE = SPECIMEN / "src/main.cpp"
PLATFORMIO_FILE = SPECIMEN / "platformio.ini"
ENVIRONMENT = "rawburst019gainstep080raw32_bank32_gain"
BASELINE_SPECIMEN = ROOT / "specimens/rawburst019longcodebankruntime"
BASELINE_ENVIRONMENT = "rawburst019bankruntime080raw32_bank32_longcode"
BASELINE_REFERENCE_COMMIT = "77b20d1205e8688b1b1df60e21ff35c0011ac576"
BASELINE_SOURCE_SHA256 = "2D165602BCC39850DBE878B72CF2C1394EC543FECA0C828BA21F455C7C72464F"
BASELINE_PLATFORMIO_SHA256 = "F1E776B642FC4BB6BD8B7CE00EC4EFAFBA95868C464C2557EECCB776CD205A3A"
METADATA_SYMBOL = "sdr8266_zz_bank_candidate_metadata"
GAIN_STATE_SYMBOL = "sdr8266_gain_profile_readback"
METADATA_BYTES = 640
GAIN_STATE_BYTES = 20
BUILD_ROOT = SPECIMEN / ".pio/build"
TARGET_ELF = BUILD_ROOT / ENVIRONMENT / "firmware.elf"
TARGET_BIN = BUILD_ROOT / ENVIRONMENT / "firmware.bin"
BASELINE_BUILD_ROOT = BASELINE_SPECIMEN / ".pio/build"
BASELINE_ELF = BASELINE_BUILD_ROOT / BASELINE_ENVIRONMENT / "firmware.elf"
RECEIPT_STEM = "rawburst-bank32-gain-0.1.0-20261202"
MAP_RECEIPT = ROOT / f"evidence/build/{RECEIPT_STEM}-map.json"
BUILD_RECEIPT = ROOT / f"evidence/build/{RECEIPT_STEM}.json"
ARTIFACT = ROOT / "dist/rawburst-bank32-gain-0.1.0/sdr8266-rawburst-bank32-gain-0.1.0.bin"
CHECKSUMS = ARTIFACT.parent / "SHA256SUMS.txt"
BSS_SYMBOL_RE = re.compile(r"^([0-9A-Fa-f]+)\s+([0-9A-Fa-f]+)\s+([bB])\s+(\S+)$")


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


def _run(command: list[str], *, timeout: int = 240) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          check=True, timeout=timeout)


def _bss_symbols(nm_output: str) -> Counter[tuple[str, str, int]]:
    symbols: Counter[tuple[str, str, int]] = Counter()
    for line in nm_output.splitlines():
        match = BSS_SYMBOL_RE.fullmatch(line.strip())
        if match:
            _address, size, symbol_type, name = match.groups()
            symbols[(symbol_type, name, int(size, 16))] += 1
    return symbols


def validate_gain_state_bss_delta(
    baseline_nm: str,
    target_nm: str,
    *,
    metadata_bytes: int = METADATA_BYTES,
    gain_state_bytes: int = GAIN_STATE_BYTES,
) -> dict[str, Any]:
    """Require only the declared bank metadata and readback state in new BSS."""
    baseline = _bss_symbols(baseline_nm)
    target = _bss_symbols(target_nm)
    added = target - baseline
    removed = baseline - target
    metadata_identity = ("B", METADATA_SYMBOL, metadata_bytes)
    metadata_matches_baseline = baseline[metadata_identity] == 1
    metadata_matches_target = target[metadata_identity] == 1
    expected = Counter({("B", GAIN_STATE_SYMBOL, gain_state_bytes): 1})
    render = lambda items: [
        {"type": kind, "name": name, "bytes": size, "count": count}
        for (kind, name, size), count in sorted(items.items())
    ]
    return {
        "result": ("PASS" if added == expected and not removed and
                   metadata_matches_baseline and metadata_matches_target else "FAIL"),
        "method": "nm_allocated_bss_symbol_delta",
        "expected_only_additions": render(expected),
        "metadata_symbol_already_present_in_baseline": METADATA_SYMBOL,
        "metadata_symbol_matches_baseline_and_target": (
            metadata_matches_baseline and metadata_matches_target),
        "added_symbols": render(added),
        "removed_symbols": render(removed),
        "baseline_bss_symbol_count": sum(baseline.values()),
        "target_bss_symbol_count": sum(target.values()),
    }


def validate_target_settings(
    config_path: Path = PLATFORMIO_FILE,
    source_path: Path = SOURCE,
) -> dict[str, Any]:
    config = configparser.ConfigParser(interpolation=None)
    if not config.read(config_path, encoding="utf-8"):
        raise ValueError(f"could not read PlatformIO config {config_path}")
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
        "-D SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS=1",
        "-D SDR_RAWBURST_BANK_PERIOD_US=100000",
    }
    source = source_path.read_text(encoding="utf-8")
    markers = (
        "BANK32-GAIN-0.1.0", "SDR_RAWBURST_ENABLE_RAW32_GAIN_STEPS",
        "bool parseGainIndex(", "gainPbusBank3Address2",
        "sdr8266_gain_profile_readback", "gain_profile_readback_verified",
        "raw32_gain_steps",
        "parsed > 2u", "uint8_t gainIndex = sdr8266_gain_profile_readback.selectedIndex;",
        "zero is the boot default", "6u + 8u * static_cast<uint32_t>(gainIndex)",
        "pbusBank2Address1 == 0x1c6u",
        "pbusBank3Address1 == gainPbusBank3Address1",
        "pbusBank3Address2 == gainPbusBank3Address2",
        "layoutReadback == kExpectedLayout", "radioOff();",
    )
    missing = [marker for marker in markers if marker not in source]
    setup = source.split("void setup()", 1)[1] if "void setup()" in source else ""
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
            not required.issubset(flags) or missing or
            "pbus_set_rxbbgain" in source or
            "radioOff();" not in setup or setup.find("radioOff();") > setup.find("READY") or
            "TX START" in source or "txSend" in source or "transmitPacket" in source):
        raise ValueError("gain-step build flags/source markers differ from exact profile")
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
        "reported_version": "BANK32-GAIN-0.1.0",
        "bank_rows": 32,
        "samples_per_row": 64,
        "metadata_bytes": METADATA_BYTES,
        "first_row_us": 1000,
        "row_period_us": 100000,
        "row_schedule_span_us": 3100000,
        "receiver_lease_ms": 8000,
        "gain_indices": [0, 1, 2],
        "gain_profiles_pbus_bank3_address_1_2": {"0": [0, 6], "1": [0, 14], "2": [0, 22]},
        "gain_state_bss_bytes": GAIN_STATE_BYTES,
        "build_flags": flags,
        "transmit_path": "NOT-PRESENT",
        "startup_radio_state": "OFF; source inspection only",
        "gain_profile_change": "INIT only; third positional field explicit; retained after successful readback until reset",
        "source_off_physical_qualification": "NOT-RUN",
    }


def _build(pio: str, specimen: Path, environment: str,
           force: bool) -> subprocess.CompletedProcess[str]:
    command = [pio, "run", "-d", specimen.relative_to(ROOT).as_posix(), "-e", environment]
    if force:
        _run(command + ["-t", "clean"])
    return _run(command)


def _pinned_source_hashes() -> dict[str, str]:
    sys.path.insert(0, str(ROOT / "tools"))
    from build_rawburst_bank_runtime import _pinned_sources
    return _pinned_sources()


def validate_baseline_project() -> dict[str, str]:
    """Pin the comparison target to the preserved historical BANK32 source."""
    baseline_source = BASELINE_SPECIMEN / "src/main.cpp"
    baseline_platformio = BASELINE_SPECIMEN / "platformio.ini"
    source_hash = _sha256_file(baseline_source)
    platformio_hash = _sha256_file(baseline_platformio)
    if source_hash != BASELINE_SOURCE_SHA256 or platformio_hash != BASELINE_PLATFORMIO_SHA256:
        raise ValueError(
            "historical BANK32 baseline must match the preserved 77b20d1 source and PlatformIO files")
    return {
        "reference_commit": BASELINE_REFERENCE_COMMIT,
        "source_file": baseline_source.relative_to(ROOT).as_posix(),
        "source_sha256": source_hash,
        "platformio_file": baseline_platformio.relative_to(ROOT).as_posix(),
        "platformio_sha256": platformio_hash,
    }


def build_and_receipt(*, force: bool = False) -> dict[str, Any]:
    pins = _pinned_source_hashes()
    baseline_source = validate_baseline_project()
    settings = validate_target_settings()
    pio = _find_tool("pio")
    baseline_build = _build(pio, BASELINE_SPECIMEN, BASELINE_ENVIRONMENT, force)
    target_build = _build(pio, SPECIMEN, ENVIRONMENT, force)
    if not BASELINE_ELF.is_file() or not TARGET_ELF.is_file() or not TARGET_BIN.is_file():
        raise FileNotFoundError("expected baseline/runtime ELF or gain candidate image is missing")

    sys.path.insert(0, str(ROOT / "tools"))
    from qualify_rawburst_bank_runtime import inspect_runtime

    nm = _find_tool("xtensa-lx106-elf-nm")
    size_tool = _find_tool("xtensa-lx106-elf-size")
    map_result = inspect_runtime(
        TARGET_ELF, BASELINE_ELF, nm=nm, size_tool=size_tool,
        metadata_bytes=METADATA_BYTES)
    baseline_nm = subprocess.check_output([nm, "-S", "-n", str(BASELINE_ELF)], text=True)
    target_nm = subprocess.check_output([nm, "-S", "-n", str(TARGET_ELF)], text=True)
    bss_delta = validate_gain_state_bss_delta(baseline_nm, target_nm)
    geometry = map_result["geometry_validation"]
    checks = geometry["checks"]
    checks.pop("bss_growth_is_metadata_only", None)
    # The .bss section delta can be smaller than the symbol allocation because
    # the linker may consume up to four bytes of trailing alignment padding.
    checks["bss_growth_matches_gain_state_with_alignment"] = (
        GAIN_STATE_BYTES - 4 <= geometry["bss_growth_bytes"] <= GAIN_STATE_BYTES)
    checks["bss_symbol_delta_is_exact"] = bss_delta["result"] == "PASS"
    geometry["bss_symbol_delta_validation"] = bss_delta
    geometry["issues"] = [name for name, passed in checks.items() if not passed]
    geometry["result"] = "PASS" if not geometry["issues"] else "FAIL"
    geometry["bss_growth_expected_symbol_bytes"] = GAIN_STATE_BYTES
    geometry["bss_growth_allowed_section_bytes"] = [GAIN_STATE_BYTES - 4,
                                                     GAIN_STATE_BYTES]
    map_result["scope"] = (
        "Static ELF geometry and section-size comparison against the same-source, "
        "gain-candidate-disabled BANK32-0.1.2 target. Exact BSS additions are limited "
        "to the 20-byte gain readback receipt; the 640-byte bank metadata already "
        "exists in both images."
    )
    retained_issues = [issue for issue in map_result["issues"]
                       if issue != "bss_growth_is_metadata_only"]
    map_result["issues"] = list(dict.fromkeys(geometry["issues"] + retained_issues))
    map_result["result"] = "PASS" if not map_result["issues"] else "FAIL"
    MAP_RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    MAP_RECEIPT.write_text(json.dumps(map_result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    if map_result["result"] != "PASS":
        raise ValueError("gain candidate static map failed: " + ", ".join(map_result["issues"]))

    image_info = _run([sys.executable, "-m", "esptool", "--chip", "esp8266",
                       "image_info", str(TARGET_BIN)])
    if not re.search(r"Checksum: .*\(valid\)", image_info.stdout):
        raise ValueError("esptool image checksum/header validation did not pass")
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(TARGET_BIN, ARTIFACT)
    CHECKSUMS.write_text(f"{_sha256_file(ARTIFACT)}  {ARTIFACT.name}\n",
                         encoding="utf-8", newline="\n")

    receipt = {
        "schema": "sdr8266-rawburst-gain-bank-build/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "image_header_and_checksum": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "built_from_commit": _run(["git", "rev-parse", "HEAD"]).stdout.strip(),
        "pinned_tx021_source_hashes": pins,
        "specimen": "rawburst-bank32-gain-0.1.0",
        "source_file": SOURCE.relative_to(ROOT).as_posix(),
        "source_sha256": _sha256_file(SOURCE),
        "source_sha256_normalized_lf": _sha256_lf(SOURCE),
        "baseline_source_file": (BASELINE_SPECIMEN / "src/main.cpp").relative_to(ROOT).as_posix(),
        "baseline_source_sha256": _sha256_file(BASELINE_SPECIMEN / "src/main.cpp"),
        "baseline_platformio_file": (BASELINE_SPECIMEN / "platformio.ini").relative_to(ROOT).as_posix(),
        "baseline_platformio_sha256": _sha256_file(BASELINE_SPECIMEN / "platformio.ini"),
        "baseline_source_identity": baseline_source,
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
        "runtime_heap": "NOT-RUN; fresh target INFO and source-off acquisition required",
        "target_execution": "NOT-RUN",
        "physical_execution": "NOT-RUN",
        "scope": (
            "Compile-only receive-mode BANK32 candidate with three readback-verified relative PBUS profiles. "
            "It does not establish target runtime behavior, gain in dB, RF level, or sample provenance."
        ),
    }
    BUILD_RECEIPT.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    return receipt


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="clean the baseline and gain candidate build environments")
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
