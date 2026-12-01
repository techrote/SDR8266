#!/usr/bin/env python3
"""Build and hash the isolated serial-only ESP8266 SYNC diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN = ROOT / "specimens" / "uart-sync-diagnostic-0.1.0"
SPECIMEN_ID = "uart-sync-diagnostic-0.1.0"
SOURCE = SPECIMEN / "src" / "main.cpp"
CONFIG = SPECIMEN / "platformio.ini"
DEFAULT_ARTIFACT_DIR = ROOT / "dist" / SPECIMEN_ID
DEFAULT_RECEIPT_DIR = ROOT / "evidence" / "build"
PROFILES = (
    ("uart_sync_diag_0_1_0_115200", 115200),
    ("uart_sync_diag_0_1_0_460800", 460800),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def sha256_text(path: Path) -> str:
    """Hash UTF-8 text with platform line endings normalized to LF."""
    with path.open("r", encoding="utf-8", newline=None) as handle:
        content = handle.read()
    return hashlib.sha256(content.encode("utf-8")).hexdigest().upper()


def build(artifact_dir: Path, receipt_dir: Path) -> list[dict[str, object]]:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    receipt_dir.mkdir(parents=True, exist_ok=True)
    receipts: list[dict[str, object]] = []
    for environment, baud in PROFILES:
        subprocess.run(
            [sys.executable, "-m", "platformio", "run", "-d", str(SPECIMEN),
             "-e", environment],
            cwd=ROOT, check=True)
        image = SPECIMEN / ".pio" / "build" / environment / "firmware.bin"
        if not image.is_file():
            raise FileNotFoundError(f"PlatformIO did not produce {image}")
        subprocess.run(
            [sys.executable, "-m", "esptool", "--chip", "esp8266", "image_info", str(image)],
            cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        artifact = artifact_dir / f"sdr8266-uart-sync-diagnostic-0.1.0-{baud}.bin"
        shutil.copy2(image, artifact)
        artifact_sha256 = sha256(artifact)
        receipt: dict[str, object] = {
            "claim_class": "TARGET-BUILD",
            "result": "PASS",
            "specimen": f"{SPECIMEN_ID}-{baud}",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "execution_scope": "Built and ESP8266 image-validated; not flashed or run on hardware",
            "source_file": SOURCE.relative_to(ROOT).as_posix(),
            "source_sha256": sha256_text(SOURCE),
            "platformio_file": CONFIG.relative_to(ROOT).as_posix(),
            "platformio_sha256": sha256_text(CONFIG),
            "environment": environment,
            "artifact_file": artifact.name,
            "artifact_path": artifact.relative_to(ROOT).as_posix(),
            "artifact_bytes": artifact.stat().st_size,
            "artifact_sha256": artifact_sha256,
            "firmware_file": artifact.name,
            "bytes": artifact.stat().st_size,
            "sha256": artifact_sha256,
            "image_header_and_checksum": "PASS",
            "target": {
                "platform": "espressif8266@4.2.1",
                "framework": "arduino-esp8266 3.30102.0",
                "board": "esp12e",
                "cpu_hz": 80000000,
                "runtime_baud": baud,
                "serial_format": "8N1",
                "sync_response_lengths": [9, 41, 73],
                "radio_initialization": "NONE_IN_TARGET_SOURCE",
                "transmitter_api": "NONE_IN_TARGET_SOURCE",
            },
            "settings": {
                "platform": "espressif8266@4.2.1",
                "framework": "framework-arduinoespressif8266 @ 3.30102.0",
                "board_profile": "esp12e",
                "cpu_hz": "80000000L",
                "flash_hz": "40000000L",
                "flash_mode": "dout",
                "runtime_serial_baud": str(baud),
                "runtime_serial_format": "8N1",
            },
        }
        receipt_path = receipt_dir / f"{SPECIMEN_ID}-{baud}.json"
        receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
        receipts.append(receipt)
    sums = "".join(f"{item['artifact_sha256']}  {item['artifact_file']}\n"
                   for item in receipts)
    (artifact_dir / "SHA256SUMS.txt").write_text(sums, encoding="ascii", newline="\n")
    return receipts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument("--receipt-dir", type=Path, default=DEFAULT_RECEIPT_DIR)
    args = parser.parse_args()
    artifact_dir = args.artifact_dir if args.artifact_dir.is_absolute() else ROOT / args.artifact_dir
    receipt_dir = args.receipt_dir if args.receipt_dir.is_absolute() else ROOT / args.receipt_dir
    result = build(artifact_dir, receipt_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
