#!/usr/bin/env python3
"""Create a pinned build receipt for the radio-off cache-residency discriminator."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT))
import capture_cache_residency as CAPTURE  # noqa: E402

PROFILE = CAPTURE.PROFILE
EXPECTED_IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SOURCE_PATHS = (
    "CMakeLists.txt", "sdkconfig.defaults", "main/CMakeLists.txt", "main/main.c",
    "capture_cache_residency.py", "raw_geometry_analysis.py",
    "../gdma-eof-geometry-1052-tail-prefill-crossover/capture_prefill_crossover.py",
)

GEOMETRIES = {CAPTURE.GEOMETRY_ID: list(CAPTURE.RX_LENGTHS)}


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
        "schema": "s3-gdma-eof-geometry-1052-cache-residency-build/1",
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
            "dma_cache_split_helper_source_sha256": {
                relative: sha256(idf_root / relative)
                for relative in (
                    "components/esp_hw_support/dma/esp_dma_utils.c",
                    "components/esp_hw_support/dma/include/esp_private/esp_dma_utils.h",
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
            "configured_burst_sizes": [32],
            "destination_phase_bytes": 0,
            "source_phase_bytes": 0,
            "source_tail_discriminator": {
                "offset_bytes": CAPTURE.TRANSFER_BYTES,
                "length_bytes": CAPTURE.SOURCE_TAIL_TEST_BYTES,
                "pattern_base": CAPTURE.SOURCE_TAIL_PATTERN_BASE,
                "pattern_period_bytes": 32,
            },
            "destination_cache_residency": {
                "operations": sorted({row["operation"] for row in CAPTURE.CONDITION_MATRIX}),
                "dma_extensions_bytes": [5],
                "prefill_bytes": list(CAPTURE.PREFILLS),
                "cache_treatments": ["cold_after_c2m_invalidate", "warm_read_before_operation"],
                "cache_window_offset_bytes": CAPTURE.TAIL_OFFSET,
                "cache_window_bytes": CAPTURE.TAIL_BYTES,
                "external_cache_line_bytes": 32,
                "pre_operation_sync_flags": ["ESP_CACHE_MSYNC_FLAG_DIR_C2M", "ESP_CACHE_MSYNC_FLAG_INVALIDATE"],
                "post_operation_sync_flags": ["ESP_CACHE_MSYNC_FLAG_DIR_M2C"],
                "snapshots": ["warm_read", "pre_m2c_snapshot", "post_m2c_snapshot"],
                "cpu_zero_write_offset_bytes": 1057,
                "cpu_zero_write_bytes": 26,
                "condition_count": len(CAPTURE.CONDITION_MATRIX),
                "full_destination_allocation_captured": True,
                "allocation_bytes": CAPTURE.ALLOCATION_BYTES,
            },
            "condition_count_total": len(CAPTURE.CONDITIONS),
            "condition_matrix": CAPTURE.CONDITION_MATRIX,
            "fixed_destination_offset": {
                "second_segment_offset": 64,
                "allocation_bytes": 1152,
                "configured_burst_sizes": [32],
                "first_descriptor_cuts": [CAPTURE.RX_LENGTHS[0]],
            },
            "eof": "terminal descriptor only",
            "descriptor_partitions": GEOMETRIES,
            "destination_domains": ["psram"],
            "repetitions_per_condition": 3,
            "raw_descriptor_bytes_emitted_before_cleanup": True,
            "idf_cache_merge_helper_used": False,
        },
        "image": {
            "file": image.name,
            "bytes": image.stat().st_size,
            "sha256": sha256(image),
            "flash_offset": "0x10000",
            "application_only": True,
        },
        "scope": (
            "Radio-off ESP32-S3 AHB-GDMA memory-to-memory cache-residency experiment. RX is fixed at 1,052 bytes "
            "with cut 33/1019, shared PSRAM destination offset 64, and configured burst 32. TX extension 5 is "
            "tested with cold and explicitly cache-warmed destination windows under full-allocation prefill 0xA5/0x5A. "
            "Warm, pre-M2C, and post-M2C window bytes plus the complete post-M2C allocation are captured. Matching "
            "warm no-DMA and CPU-zero controls verify canary preservation and CPU writeback. The exact IDF sync flags "
            "are recorded. No Wi-Fi/PHY or RF path."
        ),
    }
    output = image.with_suffix(".build.json")
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
