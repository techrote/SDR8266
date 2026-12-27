#!/usr/bin/env python3
"""Create the pinned source/toolchain receipt for the small S3 GDMA probe."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
PROFILE = "s3-gdma-eof-probe-0.1.1"
EXPECTED_IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
SOURCE_PATHS = (
    "CMakeLists.txt",
    "sdkconfig.defaults",
    "main/CMakeLists.txt",
    "main/main.c",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        text=True,
        capture_output=True,
    )
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--idf-root", required=True, type=Path)
    parser.add_argument("--patch", required=True, type=Path)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    args = parser.parse_args()

    idf_root = args.idf_root.resolve()
    patch_path = args.patch.resolve()
    build_dir = args.build_dir.resolve()
    image = args.image.resolve()
    commit = git(idf_root, "rev-parse", "HEAD")
    if commit != EXPECTED_IDF_COMMIT:
        raise SystemExit(f"unexpected ESP-IDF base commit: {commit}")
    generated_sdkconfig = build_dir / "sdkconfig"
    if not image.is_file() or not generated_sdkconfig.is_file():
        raise SystemExit("image or generated sdkconfig is missing")

    receipt = {
        "schema": "s3-gdma-eof-probe-build/1",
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
            "sdkconfig_sha256": sha256(generated_sdkconfig),
            "source_sha256": {relative: sha256(PROJECT / relative) for relative in SOURCE_PATHS},
            "radio_initialization_in_source": False,
            "psram_or_rf_path_in_source": False,
            "components": ["esp_hw_support", "esp_system"],
            "console": "USB Serial/JTAG",
        },
        "image": {
            "file": image.name,
            "bytes": image.stat().st_size,
            "sha256": sha256(image),
            "flash_offset": "0x10000",
            "application_only": True,
        },
        "scope": (
            "Radio-off internal-SRAM AHB-GDMA memory-to-memory descriptor EOF observation; "
            "no PSRAM traffic, Wi-Fi/PHY initialization, RF acquisition, or RF transmission."
        ),
    }
    output = image.with_suffix(".build.json")
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
