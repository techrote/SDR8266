#!/usr/bin/env python3
"""Create a pinned build receipt for the radio-off GDMA source-phase probe."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

PROJECT = Path(__file__).resolve().parent
PROFILE = "s3-gdma-eof-geometry-1052-source-phase-sweep-0.6.0"
EXPECTED_IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SOURCE_PATHS = ("CMakeLists.txt", "sdkconfig.defaults", "main/CMakeLists.txt", "main/main.c")
GEOMETRIES = {
    "g1052": [1052],
    "g28-1024": [28, 1024],
    "g32-1020": [32, 1020],
    "g33-1019": [33, 1019],
    "g48-1004": [48, 1004],
}
PHASES_BY_BURST = {16: [0, 4, 8, 12], 32: [0, 8, 16, 24], 64: [0, 16, 32, 48]}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          text=True, capture_output=True).stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--idf-root", required=True, type=Path)
    parser.add_argument("--patch", required=True, type=Path)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--size-report", required=True, type=Path)
    args = parser.parse_args()
    idf_root = args.idf_root.resolve()
    patch_path = args.patch.resolve()
    build_dir = args.build_dir.resolve()
    image = args.image.resolve()
    size_report = args.size_report.resolve()
    commit = git(idf_root, "rev-parse", "HEAD")
    if commit != EXPECTED_IDF_COMMIT:
        raise SystemExit(f"unexpected ESP-IDF base commit: {commit}")
    sdkconfig = build_dir / "sdkconfig"
    if not image.is_file() or not sdkconfig.is_file() or not size_report.is_file():
        raise SystemExit("image, generated sdkconfig, or IDF size report is missing")
    size_text = size_report.read_text(encoding="utf-8", errors="replace")

    def memory_row(name: str) -> dict[str, int]:
        match = re.search(
            rf"^\|\s+{re.escape(name)}\s+\|\s+(\d+)\s+\|\s+[\d.]+\s+\|\s+(\d+)\s+\|\s+(\d+)\s+\|$",
            size_text, re.MULTILINE)
        if not match:
            raise SystemExit(f"IDF size output is missing the {name} memory row")
        return {"used_bytes": int(match.group(1)), "remaining_bytes": int(match.group(2)),
                "total_bytes": int(match.group(3))}

    total = re.search(r"^Total image size:\s+(\d+) bytes", size_text, re.MULTILINE)
    if not total:
        raise SystemExit("IDF size output is missing total image size")
    generated_config = sdkconfig.read_text(encoding="utf-8", errors="replace")
    required_config = (
        "CONFIG_SPIRAM=y", "CONFIG_SPIRAM_MODE_QUAD=y", "CONFIG_SPIRAM_SPEED_40M=y",
        "CONFIG_SPIRAM_BOOT_INIT=y", "CONFIG_SPIRAM_USE_CAPS_ALLOC=y",
        "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_240=y",
    )
    if any(item not in generated_config for item in required_config):
        raise SystemExit("generated sdkconfig does not contain the pinned PSRAM/CPU profile")

    receipt = {
        "schema": "s3-gdma-eof-geometry-1052-source-phase-sweep-build/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "profile": PROFILE,
        "target": "esp32s3",
        "idf": {
            "version": "v5.5.5",
            "base_commit": commit,
            "worktree": str(idf_root),
            "instrumentation_patch": patch_path.name,
            "instrumentation_patch_sha256": sha256(patch_path),
            "gdma_source_sha256": {
                relative: sha256(idf_root / relative)
                for relative in (
                    "components/esp_hw_support/dma/gdma.c",
                    "components/esp_hw_support/dma/gdma_link.c",
                    "components/esp_hw_support/dma/include/esp_private/gdma.h",
                    "components/esp_hw_support/dma/include/esp_private/gdma_link.h",
                )
            },
        },
        "build": {
            "sdkconfig_sha256": sha256(sdkconfig),
            "source_sha256": {relative: sha256(PROJECT / relative) for relative in SOURCE_PATHS},
            "size_report": {
                "file": size_report.name,
                "sha256": sha256(size_report),
                "command": "idf.py size",
                "diram": memory_row("DIRAM"),
                "iram": memory_row("IRAM"),
                "total_image_size_bytes": int(total.group(1)),
            },
            "radio_initialization_in_source": False,
            "rf_path_in_source": False,
            "psram_boot_initialization_enabled": True,
            "psram_allocations_in_source": True,
            "psram_mode": "quad",
            "psram_clock_mhz": 40,
            "cpu_clock_mhz": 240,
            "components": ["esp_hw_support", "esp_system", "esp_psram", "esp_mm", "esp_timer", "heap", "hal"],
            "console": "USB Serial/JTAG",
        },
        "experiment": {
            "transfer_bytes": 1052,
            "configured_burst_sizes": [16, 32, 64],
            "destination_phase_bytes": 0,
            "source_phases_by_burst_bytes": PHASES_BY_BURST,
            "condition_count_per_memory_domain": len(GEOMETRIES) * sum(map(len, PHASES_BY_BURST.values())),
            "eof": "terminal descriptor only",
            "descriptor_partitions": GEOMETRIES,
            "destination_domains": ["internal_sram", "psram"],
            "repetitions_per_condition": 3,
            "raw_descriptor_bytes_emitted_after_dma": True,
        },
        "image": {
            "file": image.name,
            "bytes": image.stat().st_size,
            "sha256": sha256(image),
            "flash_offset": "0x10000",
            "application_only": True,
        },
        "scope": (
            "Radio-off ESP32-S3 AHB-GDMA memory-to-memory transfer with a fixed 1,052-byte logical payload "
            "placed at selected phases inside a 64-byte-aligned 4 KiB internal-SRAM source region; one of "
            "five terminal-EOF RX descriptor geometries; internal-SRAM or PSRAM destination fixed at phase "
            "zero; configured 16-, 32-, or 64-byte burst; full source backing region, source pointer, and "
            "raw destination segments recorded for independent byte analysis; no Wi-Fi/PHY or RF path."
        ),
    }
    output = image.with_suffix(".build.json")
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
