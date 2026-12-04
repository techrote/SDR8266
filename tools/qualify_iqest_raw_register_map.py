#!/usr/bin/env python3
"""Check linked ESP8266 raw-register buffer placement and SRAM headroom."""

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

DRAM_BASE = 0x3FFE8000
DRAM_END = 0x3FFFC000
RAW_REGISTER_BYTES = 64 * 16 * 12
MIN_STATIC_HEADROOM = 16 * 1024
MIN_RUNTIME_HEAP = 12 * 1024


def parse_nm_symbols(output: str) -> tuple[dict[str, int], dict[str, int], dict[str, str]]:
    addresses: dict[str, int] = {}
    sizes: dict[str, int] = {}
    kinds: dict[str, str] = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 3:
            continue
        try:
            address = int(fields[0], 16)
        except ValueError:
            continue
        if len(fields) >= 4:
            try:
                size = int(fields[1], 16)
            except ValueError:
                size = 0
                kind = fields[1]
                name = fields[2]
            else:
                kind = fields[2]
                name = fields[3]
        else:
            size = 0
            kind = fields[1]
            name = fields[2]
        addresses[name] = address
        sizes[name] = size
        kinds[name] = kind
    return addresses, sizes, kinds


def inspect_nm_output(output: str, elf_sha256: str | None = None) -> dict[str, Any]:
    addresses, sizes, kinds = parse_nm_symbols(output)
    names = ("_data_start", "_bss_start", "_bss_end", "_heap_start",
             "sdr8266_rx_raw_register_capture")
    missing = [name for name in names if name not in addresses]
    issues = ["ELF is missing required symbols: " + ", ".join(missing)] if missing else []
    if not missing:
        raw_start = addresses["sdr8266_rx_raw_register_capture"]
        raw_end = raw_start + sizes["sdr8266_rx_raw_register_capture"]
        bss_start = addresses["_bss_start"]
        bss_end = addresses["_bss_end"]
        heap_start = addresses["_heap_start"]
        headroom = DRAM_END - heap_start
        if addresses["_data_start"] != DRAM_BASE:
            issues.append("data segment does not begin at expected ESP8266 DRAM base")
        if sizes["sdr8266_rx_raw_register_capture"] != RAW_REGISTER_BYTES:
            issues.append("raw-register capture buffer size is not exactly 12288 bytes")
        if kinds["sdr8266_rx_raw_register_capture"].upper() != "B":
            issues.append("raw-register capture buffer is not zero-initialized BSS")
        if raw_start < bss_start or raw_end > bss_end:
            issues.append("raw-register capture buffer is not fully inside BSS")
        if raw_start & 3:
            issues.append("raw-register capture buffer is not 32-bit aligned")
        if heap_start != bss_end:
            issues.append("heap start does not match the linked BSS end")
        if headroom < MIN_STATIC_HEADROOM:
            issues.append("linked DRAM leaves less than 16 KiB above heap start")
    else:
        raw_start = raw_end = bss_start = bss_end = heap_start = headroom = 0
    return {
        "schema": "sdr8266-iqest-raw-register-memory-map-v1",
        "claim_class": "TARGET-LAYOUT",
        "result": "PASS" if not issues else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elf_sha256": elf_sha256,
        "dram_base": f"0x{DRAM_BASE:08X}",
        "dram_end_exclusive": f"0x{DRAM_END:08X}",
        "raw_register_capacity": 64 * 16,
        "raw_register_record_bytes": 12,
        "raw_register_buffer_bytes": RAW_REGISTER_BYTES,
        "minimum_runtime_free_heap_bytes": MIN_RUNTIME_HEAP,
        "minimum_static_dram_headroom_bytes": MIN_STATIC_HEADROOM,
        "symbols": {
            name: (f"0x{addresses[name]:08X}" if name in addresses else None)
            for name in names
        },
        "raw_register_end_exclusive": f"0x{raw_end:08X}",
        "linked_static_headroom_bytes": max(0, headroom),
        "checks": {
            "buffer_size_exact": sizes.get("sdr8266_rx_raw_register_capture") == RAW_REGISTER_BYTES,
            "buffer_in_bss": (not missing and raw_start >= bss_start and raw_end <= bss_end),
            "buffer_zero_initialized": kinds.get("sdr8266_rx_raw_register_capture", "").upper() == "B",
            "buffer_aligned": not missing and (raw_start & 3) == 0,
            "heap_follows_bss": not missing and heap_start == bss_end,
            "static_headroom_at_least_16k": not missing and headroom >= MIN_STATIC_HEADROOM,
        },
        "issues": issues,
        "scope": (
            "Linked ELF placement and conservative static headroom only. "
            "Runtime free heap is separately admitted before RX preparation."
        ),
    }


def _nm_candidates() -> list[Path]:
    suffix = ".exe" if sys.platform == "win32" else ""
    return [Path.home() / ".platformio" / "packages" / "toolchain-xtensa" /
            "bin" / f"xtensa-lx106-elf-nm{suffix}"]


def inspect_elf(elf: Path, nm: str | None = None) -> dict[str, Any]:
    nm_path = nm or shutil.which("xtensa-lx106-elf-nm")
    if nm_path is None:
        nm_path = next((str(path) for path in _nm_candidates() if path.is_file()), None)
    if not nm_path:
        raise RuntimeError("xtensa-lx106-elf-nm not found; install the pinned PlatformIO toolchain")
    output = subprocess.check_output([nm_path, "-S", "-n", str(elf)], text=True)
    return inspect_nm_output(output, hashlib.sha256(elf.read_bytes()).hexdigest().upper())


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
