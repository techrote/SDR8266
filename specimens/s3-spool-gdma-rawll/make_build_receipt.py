#!/usr/bin/env python3
"""Create a hash-bound receipt for the isolated raw-LL GDMA specimen."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess


SOURCE_FILES = (
    "CMakeLists.txt",
    "main/CMakeLists.txt",
    "main/main.c",
    "sdkconfig.defaults",
    "build.ps1",
    "README.md",
    "make_build_receipt.py",
    "analyze_gdma_rawll.py",
    "run_physical.py",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def run_text(args: list[str]) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", required=True, type=Path)
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--sdkconfig", required=True, type=Path)
    parser.add_argument("--idf-root", required=True, type=Path)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f"refusing to overwrite build receipt: {args.output}")

    repo = args.repo_root.resolve()
    project = args.project_root.resolve()
    image = args.image.resolve()
    source_hashes = {}
    for relative in SOURCE_FILES:
        path = project / relative
        if not path.is_file():
            raise SystemExit(f"source file is missing: {path}")
        source_hashes[path.relative_to(repo).as_posix()] = sha256(path)
    manifest = "".join(f"{name} {digest}\n" for name, digest in sorted(source_hashes.items()))
    source_manifest_sha256 = hashlib.sha256(manifest.encode("utf-8")).hexdigest().upper()
    idf_commit = run_text(["git", "-C", str(args.idf_root), "rev-parse", "HEAD"])
    if idf_commit != "b774170ff46c393eeb5e495ea37936038d3f4f4f":
        raise SystemExit(f"unexpected ESP-IDF commit {idf_commit}")
    compiler = run_text(["xtensa-esp-elf-gcc", "--version"]).splitlines()[0]
    config = args.sdkconfig.read_text(encoding="utf-8", errors="replace").splitlines()
    selected_config = [line for line in config if line.startswith((
        "CONFIG_IDF_TARGET=", "CONFIG_ESPTOOLPY_FLASH", "CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=",
        "CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_", "CONFIG_SPIRAM_MODE_", "CONFIG_SPIRAM_SPEED_",
        "CONFIG_SPIRAM_USE_CAPS_ALLOC=", "CONFIG_SPIRAM_BOOT_INIT=",
        "CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY",
    ))]
    receipt = {
        "schema": "sdr8266.s3-spool-gdma-rawll-build/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "profile": "s3-spool-gdma-rawll-0.1.0",
        "target": "esp32s3",
        "idf": {"version": "5.5.5", "commit": idf_commit},
        "compiler": compiler,
        "image": {"file": image.name, "bytes": image.stat().st_size, "sha256": sha256(image)},
        "image_app_offset_if_flashed": "0x10000",
        "source_manifest_sha256": source_manifest_sha256,
        "source_files": source_hashes,
        "sdkconfig_sha256": sha256(args.sdkconfig),
        "sdkconfig_selected": selected_config,
        "build_command": "idf.py -C <specimen> -B <build-dir> -D IDF_TARGET=esp32s3 -D SDKCONFIG=<build-dir>/sdkconfig -D SDKCONFIG_DEFAULTS=<specimen>/sdkconfig.defaults build",
        "radio_initialization": "absent",
        "startup_behavior": "waits for explicit RUN; no benchmark on boot",
        "physical_execution": "NOT-RUN",
        "scope": "synthetic finite internal-to-PSRAM M2M copy with direct LL descriptor rearm/start/stop and raw-status polling under local interrupt masking; not RF acquisition or receiver performance",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "receipt": str(args.output),
        "image_sha256": receipt["image"]["sha256"],
        "source_manifest_sha256": source_manifest_sha256,
        "physical_execution": "NOT-RUN",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
