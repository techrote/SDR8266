#!/usr/bin/env python3
"""Create the pinned source/toolchain receipt for the S3 GDMA callback probe."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parents[2]
PROFILE = "s3-gdma-eof-cycle-cost-0.1.0"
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
    generated_sdkconfig = build_dir / "sdkconfig"
    if not image.is_file() or not generated_sdkconfig.is_file() or not size_report.is_file():
        raise SystemExit("image, generated sdkconfig, or IDF size report is missing")

    size_text = size_report.read_text(encoding="utf-8", errors="replace")

    def memory_row(name: str) -> dict[str, int]:
        match = re.search(
            rf"^\|\s+{re.escape(name)}\s+\|\s+(\d+)\s+\|\s+[\d.]+\s+\|\s+(\d+)\s+\|\s+(\d+)\s+\|$",
            size_text,
            re.MULTILINE,
        )
        if not match:
            raise SystemExit(f"IDF size output is missing the {name} memory row")
        return {"used_bytes": int(match.group(1)), "remaining_bytes": int(match.group(2)),
                "total_bytes": int(match.group(3))}

    total_image_match = re.search(r"^Total image size:\s+(\d+) bytes", size_text, re.MULTILINE)
    if not total_image_match:
        raise SystemExit("IDF size output is missing total image size")

    receipt = {
        "schema": "s3-gdma-eof-cycle-cost-build/1",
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
            "size_report": {
                "file": size_report.name,
                "sha256": sha256(size_report),
                "command": "idf.py size",
                "diram": memory_row("DIRAM"),
                "iram": memory_row("IRAM"),
                "total_image_size_bytes": int(total_image_match.group(1)),
            },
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
            "Radio-off internal-SRAM AHB-GDMA memory-to-memory callback-cycle measurement using a "
            "16 x 3072-byte RX chain; two CCOUNT reads bracket the bounded RX_DONE callback body "
            "in both arms, with pointer sampling selectable; no PSRAM, Wi-Fi/PHY, RF acquisition, "
            "or transmission."
        ),
    }
    output = image.with_suffix(".build.json")
    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
