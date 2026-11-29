#!/usr/bin/env python3
"""Reject raw-burst firmware whose linked SRAM capture layout is unsafe."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x3FFE8000
SAMPLE_COUNT = 2048
GUARD_WORDS = 16
STORAGE_BYTES = (SAMPLE_COUNT + GUARD_WORDS) * 4
SAVED_BYTES = SAMPLE_COUNT * 4


def _nm_candidates() -> list[Path]:
    suffix = ".exe" if sys.platform == "win32" else ""
    return [
        Path.home() / ".platformio" / "packages" / "toolchain-xtensa" / "bin" /
        f"xtensa-lx106-elf-nm{suffix}",
    ]


def _symbols(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 3:
            try:
                found[fields[-1]] = int(fields[0], 16)
            except ValueError:
                continue
    return found


def _symbol_sizes(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 4:
            try:
                found[fields[-1]] = int(fields[1], 16)
            except ValueError:
                continue
    return found


def inspect_elf(elf: Path, nm: str | None = None) -> dict[str, Any]:
    nm_path = nm or shutil.which("xtensa-lx106-elf-nm")
    if nm_path is None:
        nm_path = next((str(path) for path in _nm_candidates() if path.is_file()), None)
    if not nm_path:
        raise RuntimeError("xtensa-lx106-elf-nm not found; install the pinned PlatformIO toolchain")
    output = subprocess.check_output([nm_path, "-S", "-n", str(elf)], text=True)
    symbols = _symbols(output)
    sizes = _symbol_sizes(output)
    names = ("_data_start", "sdr8266_raw_capture_storage", "_bss_start",
             "sdr8266_raw_saved_words", "_bss_end", "_heap_start")
    missing = [name for name in names if name not in symbols]
    if missing:
        raise ValueError("ELF is missing required layout symbols: " + ", ".join(missing))

    data_start = symbols["_data_start"]
    capture_start = symbols["sdr8266_raw_capture_storage"]
    bss_start = symbols["_bss_start"]
    saved_start = symbols["sdr8266_raw_saved_words"]
    bss_end = symbols["_bss_end"]
    heap_start = symbols["_heap_start"]
    saved_end = saved_start + SAVED_BYTES
    issues: list[str] = []
    if data_start != BASE:
        issues.append(f"_data_start is 0x{data_start:08x}, expected 0x{BASE:08x}")
    if capture_start != BASE:
        issues.append(f"capture object is 0x{capture_start:08x}, expected 0x{BASE:08x}")
    if bss_start < BASE + STORAGE_BYTES:
        issues.append(".bss begins before the capture array plus 16-word guard ends")
    if saved_start < bss_start or saved_end > bss_end:
        issues.append("saved copy is not fully contained in .bss")
    if sizes.get("sdr8266_raw_capture_storage") != STORAGE_BYTES:
        issues.append("capture object size is not exactly 0x2040 bytes")
    if sizes.get("sdr8266_raw_saved_words") != SAVED_BYTES:
        issues.append("saved sample copy size is not exactly 8192 bytes")
    if heap_start != bss_end:
        issues.append("heap start does not match the end of .bss")
    if (saved_start & 3) or (saved_end & 3):
        issues.append("saved copy is not 32-bit aligned")

    digest = hashlib.sha256(elf.read_bytes()).hexdigest().upper()
    return {
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-LAYOUT",
        "result": "PASS" if not issues else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elf_file": elf.as_posix(),
        "elf_sha256": digest,
        "capture_base": f"0x{BASE:08X}",
        "capture_samples": SAMPLE_COUNT,
        "capture_bytes": SAMPLE_COUNT * 4,
        "guard_words": GUARD_WORDS,
        "guard_bytes": GUARD_WORDS * 4,
        "storage_end": f"0x{BASE + STORAGE_BYTES:08X}",
        "symbols": {
            "_data_start": f"0x{data_start:08X}",
            "sdr8266_raw_capture_storage": f"0x{capture_start:08X}",
            "_bss_start": f"0x{bss_start:08X}",
            "sdr8266_raw_saved_words": f"0x{saved_start:08X}",
            "saved_end_exclusive": f"0x{saved_end:08X}",
            "_bss_end": f"0x{bss_end:08X}",
            "_heap_start": f"0x{heap_start:08X}",
        },
        "checks": {
            "capture_is_at_data_start": data_start == BASE and capture_start == BASE,
            "capture_object_size_exact": sizes.get("sdr8266_raw_capture_storage") == STORAGE_BYTES,
            "bss_starts_after_capture_and_guard": bss_start >= BASE + STORAGE_BYTES,
            "saved_copy_within_bss": saved_start >= bss_start and saved_end <= bss_end,
            "saved_copy_size_exact": sizes.get("sdr8266_raw_saved_words") == SAVED_BYTES,
            "heap_follows_bss": heap_start == bss_end,
            "saved_copy_aligned": (saved_start & 3) == 0 and (saved_end & 3) == 0,
        },
        "issues": issues,
        "scope": "Linked ELF placement only; does not prove runtime DMA behavior or physical capture safety.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--nm", help="explicit xtensa-lx106-elf-nm executable")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        receipt = inspect_elf(args.elf, args.nm)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(receipt, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    print(rendered)
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
