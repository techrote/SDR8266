#!/usr/bin/env python3
"""Validate and package pinned ESP8266 firmware images with SHA-256 receipts."""

from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = (
    ("foundation", "diag", "foundation"),
    ("rx", "rx", "rx-iqest"),
    ("rx", "rx160", "rx-iqest"),
    ("rawburst", "rawburst", "rx-rawburst"),
    ("rawburst", "rawburst160", "rx-rawburst-160"),
    ("rawburst", "rawburst460800", "rx-rawburst-460800"),
    ("rawburst", "rawburst015115200", "rx-rawburst-160-115200"),
    ("ap-fixture", "apfixture", "ap-fixture"),
    ("tx", "fixed2412", "tx-fixed-2412"),
)


def _git_output(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def _git_bytes(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root)


def _source_provenance(root: Path, specimen: str, environment: str) -> dict[str, object]:
    """Bind a newly collected build receipt to a clean source revision.

    PlatformIO output directories are ignored and do not affect this check.
    The revision/tree IDs bind the complete repository state; the input hash
    map makes the specimen source and build configuration directly inspectable.
    """
    commit = _git_output(root, "rev-parse", "HEAD")
    tree = _git_output(root, "rev-parse", "HEAD^{tree}")
    status = _git_output(root, "status", "--porcelain=v1", "--untracked-files=all")
    if status:
        raise RuntimeError(
            "firmware build receipts require a clean Git worktree; "
            f"found changes before collecting {specimen}/{environment}"
        )

    specimen_root = f"specimens/{specimen}"
    tracked = _git_output(
        root, "ls-files", "-z", "--", specimen_root, "requirements-build.txt", "requirements.txt"
    )
    paths = sorted({
        item for item in tracked.split("\0") if item
        and (item in {"requirements-build.txt", "requirements.txt"}
             or item.startswith(specimen_root + "/"))
        and "/.pio/" not in item
    })
    if f"{specimen_root}/platformio.ini" not in paths or not any(
            item.startswith(specimen_root + "/src/") for item in paths):
        raise RuntimeError(f"tracked build inputs are incomplete for {specimen}/{environment}")
    input_hashes = {
        path: hashlib.sha256(_git_bytes(root, "show", f"HEAD:{path}")).hexdigest()
        for path in paths
    }
    return {
        "source_commit": commit,
        "source_tree": tree,
        "working_tree_clean": True,
        "build_command": ["pio", "run", "-e", environment],
        "source_input_sha256": input_hashes,
    }


def _version_and_settings(specimen: str, environment: str) -> tuple[str, dict[str, str]]:
    ini_path = ROOT / "specimens" / specimen / "platformio.ini"
    config = configparser.ConfigParser(interpolation=None)
    config.read(ini_path, encoding="utf-8")
    section = f"env:{environment}"
    values = config[section]
    match = re.search(r'SDR_FIRMWARE_VERSION=\\?"([0-9.]+)\\?"',
                      values.get("build_flags", ""))
    if not match:
        raise ValueError(f"cannot find SDR_FIRMWARE_VERSION for [{section}] in {ini_path}")
    platform = values.get("platform", "")
    framework = ""
    platform_packages = values.get("platform_packages", "")
    for line in platform_packages.splitlines():
        line = line.strip()
        if line.startswith("framework-arduinoespressif8266"):
            framework = line
            break
    settings = {
        "platform": platform,
        "framework": framework,
        "board_profile": values.get("board", ""),
        "cpu_hz": values.get("board_build.f_cpu", ""),
        "flash_hz": values.get("board_build.f_flash", ""),
        "flash_mode": values.get("board_build.flash_mode", ""),
    }
    serial_baud = re.search(r"SDR_SERIAL_BAUD=(\d+)", values.get("build_flags", ""))
    if serial_baud:
        settings["runtime_serial_baud"] = serial_baud.group(1)
        settings["runtime_serial_format"] = "8N1"
    return match.group(1), settings


def collect(output_dir: Path, binary_dir: Path | None,
            selected: list[str] | None = None,
            environment: str | None = None) -> list[dict[str, object]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    if binary_dir is not None:
        binary_dir.mkdir(parents=True, exist_ok=True)
    pio_path = shutil.which("pio") or shutil.which("platformio")
    if not pio_path:
        candidates = (Path(sys.prefix) / "Scripts" / "pio.exe",
                      Path(sys.prefix) / "bin" / "pio",
                      Path(sys.prefix) / "Scripts" / "platformio.exe",
                      Path(sys.prefix) / "bin" / "platformio")
        pio_path = next((str(path) for path in candidates if path.is_file()), None)
    if not pio_path:
        raise RuntimeError("PlatformIO executable was not found on PATH")
    pio_version = subprocess.check_output([pio_path, "--version"], text=True).strip()
    results = []
    targets = TARGETS if selected is None else tuple(
        target for target in TARGETS if target[0] in set(selected)
    )
    if environment is not None:
        targets = tuple(target for target in targets if target[1] == environment)
        if not targets:
            raise ValueError(f"no selected firmware receipt target uses environment {environment!r}")
    for specimen, environment, specimen_id in targets:
        version, settings = _version_and_settings(specimen, environment)
        source = ROOT / "specimens" / specimen / ".pio" / "build" / environment / "firmware.bin"
        if not source.is_file():
            raise FileNotFoundError(f"missing build output {source}; run pio first")
        image_check = subprocess.run(
            [sys.executable, "-m", "esptool", "--chip", "esp8266", "image_info", str(source)],
            text=True, capture_output=True, check=True)
        checksum_valid = bool(re.search(r"Checksum: .*\(valid\)", image_check.stdout))
        if not checksum_valid:
            raise RuntimeError(f"esptool image checksum failed for {source.name}")
        target_name = f"sdr8266-{specimen_id}-{version}.bin"
        destination = binary_dir / target_name if binary_dir is not None else source
        if binary_dir is not None:
            shutil.copy2(source, destination)
        digest = hashlib.sha256(destination.read_bytes()).hexdigest().upper()
        source_provenance = _source_provenance(ROOT, specimen, environment)
        manifest: dict[str, object] = {
            "specimen": f"{specimen_id}-{version}",
            "claim_class": "TARGET-BUILD",
            "result": "PASS",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "firmware_file": target_name,
            "bytes": destination.stat().st_size,
            "sha256": digest,
            "image_header_and_checksum": "PASS",
            "platformio_core": pio_version.replace("PlatformIO Core, version ", ""),
            "xtensa_toolchain_pin": "toolchain-xtensa@2.100300.220621",
            "standalone_esptool": "4.14.0",
            "settings": settings,
            **source_provenance,
        }
        receipt = output_dir / f"{specimen_id}-{version}.json"
        receipt.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        manifest["receipt_file"] = receipt.name
        results.append(manifest)
    if binary_dir is not None:
        sums = "".join(f"{item['sha256']}  {item['firmware_file']}\n" for item in results)
        (binary_dir / "SHA256SUMS.txt").write_text(sums, encoding="ascii", newline="\n")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evidence" / "build")
    parser.add_argument("--binary-dir", type=Path, default=None,
                        help="copy firmware images here; omit to validate in place without copying")
    parser.add_argument("--specimen", choices=sorted({item[0] for item in TARGETS}),
                        action="append", help="collect only this specimen; may be repeated")
    parser.add_argument("--environment", choices=sorted({item[1] for item in TARGETS}),
                        help="collect only this PlatformIO environment, useful for variants")
    args = parser.parse_args()
    results = collect(args.output_dir, args.binary_dir, args.specimen, args.environment)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
