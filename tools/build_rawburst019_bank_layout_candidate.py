#!/usr/bin/env python3
"""Build and receipt the non-runtime RAW32 bank-layout candidate."""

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
BASELINE_ENVIRONMENT = "rawburst019080raw32"
SPECIMEN = ROOT / "specimens" / "rawburst019banklayout"
SOURCE = SPECIMEN / "src" / "main.cpp"
PLATFORMIO = SPECIMEN / "platformio.ini"
PINNED_SPECIMEN = ROOT / "specimens" / "rawburst019"
PINNED_SOURCE = PINNED_SPECIMEN / "src" / "main.cpp"
PINNED_PLATFORMIO = PINNED_SPECIMEN / "platformio.ini"
TX021_PLAN = ROOT / "evidence" / "physical" / "tx021-source-state-20261201" / \
    "run-20261201T112958Z-AE1BF552D4F254B4" / "preregistration.json"
BASELINE_ELF = SPECIMEN / ".pio" / "build" / BASELINE_ENVIRONMENT / "firmware.elf"
BASELINE_MAP = ROOT / "evidence" / "build" / "rawburst-memory-map-0.1.9-bank-layout-candidate-baseline.json"
QUALIFIER = ROOT / "tools" / "qualify_rawburst_bank_layout.py"
BUILD_TOOL = Path(__file__).resolve()
CANDIDATES = (
    {
        "layout": "31x64-scratch64",
        "environment": "rawburst019banklayout080raw32_31x64",
        "reported_version": "B31x4",
        "map_receipt": ROOT / "evidence" / "build" /
            "rawburst-memory-map-0.1.9-bank-layout-candidate-31x64.json",
        "receipt": ROOT / "evidence" / "build" /
            "rawburst019-bank-layout-candidate-31x64-20261201.json",
    },
    {
        "layout": "32x64-direct",
        "environment": "rawburst019banklayout080raw32_32x64",
        "reported_version": "B32x4",
        "map_receipt": ROOT / "evidence" / "build" /
            "rawburst-memory-map-0.1.9-bank-layout-candidate-32x64.json",
        "receipt": ROOT / "evidence" / "build" /
            "rawburst019-bank-layout-candidate-32x64-20261201.json",
    },
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _file_sha256(path: Path) -> str:
    return _sha256(path.read_bytes())


def _canonical_sha256(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return _sha256(normalized)


def validate_pinned_sources() -> dict[str, str]:
    plan = json.loads(TX021_PLAN.read_text(encoding="utf-8"))
    expected_files = plan.get("implementation_file_sha256")
    if not isinstance(expected_files, dict):
        raise ValueError("frozen TX021 plan lacks pinned implementation file hashes")
    expected = {
        "specimens/rawburst019/src/main.cpp": "21322F5E3D8EA9BA1E36B378981650F8010DCF50A585F50D766E0593FFFB8D8D",
        "specimens/rawburst019/platformio.ini": "19C81B882268B3D255ABCF1CE70EE9BD1B4A1496142629152D61D8823064278F",
    }
    actual = {
        "specimens/rawburst019/src/main.cpp": _file_sha256(PINNED_SOURCE),
        "specimens/rawburst019/platformio.ini": _file_sha256(PINNED_PLATFORMIO),
    }
    for path, digest in expected.items():
        if expected_files.get(path, "").upper() != digest:
            raise ValueError(f"frozen plan's pinned digest changed for {path}")
        if actual[path] != digest:
            raise ValueError(f"plan-pinned original source/config is not byte-exact: {path}")
    return actual


def _tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    names = [name]
    if name == "esptool":
        names.append("esptool.py")
    for scripts in (Path(sys.prefix) / "Scripts",
                    Path.home() / ".platformio" / "penv" / "Scripts",
                    Path.home() / ".platformio" / "penv" / "bin"):
        for executable in names:
            candidates = (scripts / executable, scripts / f"{executable}.exe")
            candidate = next((path for path in candidates if path.is_file()), None)
            if candidate:
                return str(candidate)
    raise RuntimeError(f"{name} executable was not found")


def _run(command: list[str], *, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          check=True, timeout=timeout)


def validate_target_settings(environment: str = CANDIDATES[0]["environment"],
                             layout: str = CANDIDATES[0]["layout"]) -> dict[str, Any]:
    candidate = next((item for item in CANDIDATES
                      if item["environment"] == environment and item["layout"] == layout), None)
    if candidate is None:
        raise ValueError("candidate environment/layout pair is not a pinned variant")
    config = configparser.ConfigParser(interpolation=None)
    config.read(PLATFORMIO, encoding="utf-8")
    section = f"env:{environment}"
    if section not in config:
        raise ValueError(f"PlatformIO candidate environment is missing: {section}")
    values = config[section]
    flags = [item.strip() for item in values.get("build_flags", "").splitlines()
             if item.strip()]
    version = next((re.search(r'SDR_FIRMWARE_VERSION=\\?"([0-9.]+)\\?"', item)
                    for item in flags if "SDR_FIRMWARE_VERSION" in item), None)
    required = {
        "-D SDR_RAWBURST_ENABLE_RAW32=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREFILL_SELECTOR=1",
        "-D SDR_RAWBURST_ENABLE_RAW32_PREPARE_GO=1",
        "-D SDR_RAWBURST_BANK_LAYOUT_CANDIDATE=1",
    }
    if layout == "32x64-direct":
        required.add("-D SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE=1")
    elif "-D SDR_RAWBURST_BANK32_LAYOUT_CANDIDATE=1" in flags:
        raise ValueError("31x64 target must not enable the 32x64 direct-destination variant")
    if (version is None or version.group(1) != "0.1.9" or
            values.get("board") != "esp12e" or values.get("framework") != "arduino" or
            values.get("platform") != "espressif8266@4.2.1" or
            values.get("board_build.f_cpu") != "80000000L" or
            values.get("board_build.f_flash") != "40000000L" or
            values.get("board_build.flash_mode") != "dout" or
            values.get("upload_speed") != "115200" or
            values.get("monitor_speed") != "115200" or
            "framework-arduinoespressif8266 @ 3.30102.0" not in
            values.get("platform_packages", "") or not required.issubset(flags)):
        raise ValueError("candidate target settings differ from pinned RAW32 0.1.9 profile")
    if environment == BASELINE_ENVIRONMENT:
        raise ValueError("candidate build environment must have an isolated output directory")

    source = SOURCE.read_text(encoding="utf-8")
    source_markers = (
        "SDR_RAWBURST_BANK_LAYOUT_CANDIDATE",
        "kBankCandidateRecords = 31u",
        "kBankCandidateRecords = 32u",
        "kBankCandidateSamplesPerRecord = 64u",
        "kBankCandidateScratchSamples = 64u",
        "kBankCandidateScratchSamples = 0u",
        "sizeof(BankCandidateMetadata) == 16u",
        "sdr8266_zz_bank_candidate_metadata",
        "B31x4",
        "B32x4",
    )
    missing = [marker for marker in source_markers if marker not in source]
    if missing:
        raise ValueError("candidate source is missing geometry/safety marker(s): " + ", ".join(missing))
    if '"BANK ' in source or '"RAW32 BANK' in source:
        raise ValueError("candidate source unexpectedly adds a bank runtime command")
    return {
        "environment": environment,
        "layout_variant": layout,
        "board_profile": values.get("board"),
        "platform": values.get("platform"),
        "framework": values.get("platform_packages", "").strip(),
        "cpu_hz": values.get("board_build.f_cpu"),
        "flash_hz": values.get("board_build.f_flash"),
        "flash_mode": values.get("board_build.flash_mode"),
        "upload_speed": values.get("upload_speed"),
        "runtime_serial_baud": values.get("monitor_speed"),
        "runtime_serial_format": "8N1",
        "firmware_build_version": version.group(1),
        "reported_version": candidate["reported_version"],
        "build_flags": flags,
        "bank_runtime": "NOT-IMPLEMENTED",
        "source_tx_path": "UNCHANGED",
    }


def _build_one(candidate: dict[str, Any], settings: dict[str, Any], *,
               pio: str, baseline_build_stdout_hash: str,
               baseline_map_sha256: str, baseline_elf_sha256: str,
               pio_version: str, commit: str, tree: str,
               source_status: str, protected_pinned_sources: dict[str, str],
               force: bool) -> dict[str, Any]:
    environment = candidate["environment"]
    layout = candidate["layout"]
    elf = SPECIMEN / ".pio" / "build" / environment / "firmware.elf"
    image = SPECIMEN / ".pio" / "build" / environment / "firmware.bin"
    map_receipt_path: Path = candidate["map_receipt"]
    receipt_path: Path = candidate["receipt"]
    build = _run([pio, "run", "-d", str(SPECIMEN.relative_to(ROOT)), "-e", environment])
    if not elf.is_file() or not image.is_file():
        raise FileNotFoundError(f"isolated candidate ELF/image missing for {environment}")
    sys.path.insert(0, str(ROOT / "tools"))
    from qualify_rawburst_bank_layout import inspect_candidate

    map_receipt = inspect_candidate(elf, BASELINE_MAP, layout=layout)
    if map_receipt["result"] != "PASS":
        raise ValueError(f"candidate map/geometry failed for {layout}: " +
                         "; ".join(map_receipt.get("issues", [])))
    map_receipt_path.parent.mkdir(parents=True, exist_ok=True)
    map_receipt_path.write_text(
        json.dumps(map_receipt, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n",
    )

    esptool = _tool("esptool")
    image_info = _run([esptool, "--chip", "esp8266", "image_info", str(image)])
    image_info_text = image_info.stdout.strip()
    if not re.search(r"Checksum: .*\(valid\)", image_info_text):
        raise ValueError(f"esptool image header/checksum validation failed for {layout}")

    receipt: dict[str, Any] = {
        "schema": "sdr8266-rawburst019-bank-layout-candidate-build/2",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-BUILD",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "built_from_commit": commit,
        "built_from_tree": tree,
        "source_worktree_clean_for_source_and_config": not bool(source_status),
        "source_worktree_status": source_status,
        "source_file": SOURCE.relative_to(ROOT).as_posix(),
        "source_sha256_normalized_lf": _canonical_sha256(SOURCE),
        "platformio_file": PLATFORMIO.relative_to(ROOT).as_posix(),
        "platformio_sha256_normalized_lf": _canonical_sha256(PLATFORMIO),
        "copied_base_source": PINNED_SOURCE.relative_to(ROOT).as_posix(),
        "copied_base_source_sha256": protected_pinned_sources[
            "specimens/rawburst019/src/main.cpp"],
        "copied_base_platformio": PINNED_PLATFORMIO.relative_to(ROOT).as_posix(),
        "copied_base_platformio_sha256": protected_pinned_sources[
            "specimens/rawburst019/platformio.ini"],
        "protected_original_source_hashes": validate_pinned_sources(),
        "map_qualifier_file": QUALIFIER.relative_to(ROOT).as_posix(),
        "map_qualifier_sha256": _file_sha256(QUALIFIER),
        "build_tool_file": BUILD_TOOL.relative_to(ROOT).as_posix(),
        "build_tool_sha256": _file_sha256(BUILD_TOOL),
        "settings": settings,
        "platformio_core": pio_version,
        "build_command": [pio, "run", "-d", "specimens/rawburst019banklayout", "-e", environment],
        "layout_variant": layout,
        "same_source_baseline_environment": BASELINE_ENVIRONMENT,
        "same_source_baseline_elf_sha256": baseline_elf_sha256,
        "same_source_baseline_map_file": BASELINE_MAP.relative_to(ROOT).as_posix(),
        "same_source_baseline_map_sha256": baseline_map_sha256,
        "same_source_baseline_build_stdout_sha256": baseline_build_stdout_hash,
        "build_stdout_sha256": _sha256(build.stdout.encode("utf-8")),
        "elf_file": elf.relative_to(ROOT).as_posix(),
        "elf_sha256": _file_sha256(elf),
        "image_file": image.relative_to(ROOT).as_posix(),
        "image_bytes": image.stat().st_size,
        "image_sha256": _file_sha256(image),
        "image_header_and_checksum": "PASS",
        "image_info": image_info_text,
        "map_receipt_file": map_receipt_path.relative_to(ROOT).as_posix(),
        "map_receipt_sha256": _file_sha256(map_receipt_path),
        "receipt_file": receipt_path.relative_to(ROOT).as_posix(),
        "map_result": map_receipt["result"],
        "bss_growth_bytes": map_receipt["geometry_validation"]["bss_growth_bytes"],
        "geometry": map_receipt["geometry_validation"]["geometry"],
        "runtime_heap_measurement": "NOT-RUN",
        "target_execution": "NOT-RUN",
        "physical_execution": "NOT-RUN",
        "flash_authorization": "NOT-REQUESTED; this artifact must not be flashed",
        "scope": (
            "Compile/link geometry candidate only; no bank command or runtime scheduler is added, "
            "no source TX path is changed, and no target or physical execution is claimed."
        ),
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    return receipt


def build_candidate(*, force: bool = False) -> dict[str, Any]:
    protected_pinned_sources = validate_pinned_sources()
    for path in (SOURCE, PLATFORMIO, QUALIFIER):
        if not path.is_file():
            raise FileNotFoundError(f"required candidate build input is missing: {path.relative_to(ROOT)}")
    output_paths = [BASELINE_MAP]
    output_paths.extend(candidate[key] for candidate in CANDIDATES
                        for key in ("map_receipt", "receipt"))
    if not force and any(path.exists() for path in output_paths):
        raise FileExistsError("candidate map/build receipt exists; pass --force to replace it explicitly")

    pio = _tool("pio")
    baseline_build = _run([
        pio, "run", "-d", str(SPECIMEN.relative_to(ROOT)), "-e", BASELINE_ENVIRONMENT,
    ])
    if not BASELINE_ELF.is_file():
        raise FileNotFoundError("same-source baseline ELF was not produced")
    sys.path.insert(0, str(ROOT / "tools"))
    from qualify_rawburst_map import inspect_elf as inspect_base_map

    baseline_map = inspect_base_map(BASELINE_ELF)
    if baseline_map["result"] != "PASS":
        raise ValueError("same-source baseline map did not PASS: " +
                         "; ".join(baseline_map.get("issues", [])))
    BASELINE_MAP.parent.mkdir(parents=True, exist_ok=True)
    BASELINE_MAP.write_text(
        json.dumps(baseline_map, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n",
    )

    git = _tool("git")
    commit = _run([git, "rev-parse", "HEAD"]).stdout.strip()
    tree = _run([git, "rev-parse", "HEAD^{tree}"]).stdout.strip()
    source_status = _run([git, "status", "--porcelain", "--",
                          SOURCE.relative_to(ROOT).as_posix(),
                          PLATFORMIO.relative_to(ROOT).as_posix()]).stdout.strip()
    pio_version = _run([pio, "--version"]).stdout.strip()
    reports = [
        _build_one(
            candidate, validate_target_settings(candidate["environment"], candidate["layout"]),
            pio=pio,
            baseline_build_stdout_hash=_sha256(baseline_build.stdout.encode("utf-8")),
            baseline_map_sha256=_file_sha256(BASELINE_MAP),
            baseline_elf_sha256=_file_sha256(BASELINE_ELF),
            pio_version=pio_version,
            commit=commit,
            tree=tree,
            source_status=source_status,
            protected_pinned_sources=protected_pinned_sources,
            force=force,
        )
        for candidate in CANDIDATES
    ]
    return {
        "result": "PASS" if all(item["result"] == "PASS" for item in reports) else "FAIL",
        "protected_pinned_sources": protected_pinned_sources,
        "pinned_original_sources_result": "PASS",
        "same_source_baseline_environment": BASELINE_ENVIRONMENT,
        "same_source_baseline_map_file": BASELINE_MAP.relative_to(ROOT).as_posix(),
        "same_source_baseline_map_sha256": _file_sha256(BASELINE_MAP),
        "candidates": [
            {
                "layout_variant": item["settings"]["layout_variant"],
                "result": item["result"],
                "bss_growth_bytes": item["bss_growth_bytes"],
                "receipt_file": item["receipt_file"],
                "map_receipt_file": item["map_receipt_file"],
            }
            for item in reports
        ],
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="replace existing candidate build receipts explicitly")
    args = parser.parse_args()
    try:
        report = build_candidate(force=args.force)
    except (FileNotFoundError, FileExistsError, OSError, RuntimeError, ValueError,
            subprocess.CalledProcessError, subprocess.TimeoutExpired,
            json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
