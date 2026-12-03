#!/usr/bin/env python3
"""Validate linked storage and section growth for the executable RAW32 bank."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .qualify_rawburst_map import _symbol_sizes, _symbols, inspect_elf
except ImportError:  # Direct script execution from tools/.
    from qualify_rawburst_map import _symbol_sizes, _symbols, inspect_elf

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x3FFE8000
CAPTURE_BYTES = 2048 * 4
GUARD_BYTES = 16 * 4
STORAGE_BYTES = CAPTURE_BYTES + GUARD_BYTES
SAVED_SYMBOL = "sdr8266_raw_saved_words"
METADATA_SYMBOL = "sdr8266_zz_bank_candidate_metadata"
METADATA_BYTES = 32 * 16
REQUIRED_SYMBOLS = (
    "_data_start", "_bss_start", "_bss_end", "_heap_start",
    "sdr8266_raw_capture_storage", SAVED_SYMBOL, METADATA_SYMBOL,
)


def _size_sections(elf: Path, size_tool: str) -> dict[str, dict[str, int]]:
    output = subprocess.check_output([size_tool, "-A", str(elf)], text=True)
    sections: dict[str, dict[str, int]] = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] in {".data", ".rodata", ".bss", ".noinit"}:
            try:
                sections[fields[0]] = {"bytes": int(fields[1]), "address": int(fields[2])}
            except ValueError as exc:
                raise ValueError(f"cannot parse ELF section-size row: {line!r}") from exc
    missing = {".data", ".rodata", ".bss"} - set(sections)
    if missing:
        raise ValueError("ELF section-size output is missing: " + ", ".join(sorted(missing)))
    return sections


def validate_runtime_layout(
    symbols: dict[str, int],
    symbol_sizes: dict[str, int],
    sections: dict[str, dict[str, int]],
    baseline_sections: dict[str, dict[str, int]],
    *, metadata_bytes: int = METADATA_BYTES,
) -> dict[str, Any]:
    missing = [name for name in REQUIRED_SYMBOLS if name not in symbols]
    if missing:
        raise ValueError("runtime ELF is missing symbols: " + ", ".join(missing))

    data_start = symbols["_data_start"]
    capture_start = symbols["sdr8266_raw_capture_storage"]
    bss_start = symbols["_bss_start"]
    bss_end = symbols["_bss_end"]
    heap_start = symbols["_heap_start"]
    saved_start = symbols[SAVED_SYMBOL]
    saved_end = saved_start + symbol_sizes.get(SAVED_SYMBOL, -1)
    metadata_start = symbols[METADATA_SYMBOL]
    metadata_end = metadata_start + symbol_sizes.get(METADATA_SYMBOL, -1)
    capture_size = symbol_sizes.get("sdr8266_raw_capture_storage", -1)
    bss_bytes = bss_end - bss_start
    baseline_bss = baseline_sections[".bss"]["bytes"]
    bss_growth = sections[".bss"]["bytes"] - baseline_bss

    checks = {
        "capture_data_start": data_start == BASE and capture_start == BASE,
        "capture_and_guard_exact": capture_size == STORAGE_BYTES and
            bss_start >= BASE + STORAGE_BYTES,
        "saved_words_exact": symbol_sizes.get(SAVED_SYMBOL) == CAPTURE_BYTES,
        "metadata_exact": symbol_sizes.get(METADATA_SYMBOL) == metadata_bytes,
        "saved_inside_bss": saved_start >= bss_start and saved_end <= bss_end,
        "metadata_inside_bss": metadata_start >= bss_start and metadata_end <= bss_end,
        "saved_metadata_disjoint": max(saved_start, metadata_start) >= min(saved_end, metadata_end),
        "heap_at_bss_end": heap_start == bss_end,
        "bss_section_matches_symbols": bss_bytes == sections[".bss"]["bytes"],
        "bss_growth_is_metadata_only": bss_growth == metadata_bytes,
        "initialized_data_unchanged": sections[".data"]["bytes"] == baseline_sections[".data"]["bytes"],
    }
    issues = [name for name, passed in checks.items() if not passed]
    return {
        "result": "PASS" if not issues else "FAIL",
        "issues": issues,
        "checks": checks,
        "addresses": {
            "_data_start": f"0x{data_start:08X}",
            "capture_start": f"0x{capture_start:08X}",
            "guard_start": f"0x{BASE + CAPTURE_BYTES:08X}",
            "guard_end_exclusive": f"0x{BASE + STORAGE_BYTES:08X}",
            "_bss_start": f"0x{bss_start:08X}",
            "_bss_end": f"0x{bss_end:08X}",
            "_heap_start": f"0x{heap_start:08X}",
            "saved_start": f"0x{saved_start:08X}",
            "saved_end_exclusive": f"0x{saved_end:08X}",
            "metadata_start": f"0x{metadata_start:08X}",
            "metadata_end_exclusive": f"0x{metadata_end:08X}",
        },
        "sections": sections,
        "baseline_sections": baseline_sections,
        "bss_growth_bytes": bss_growth,
        "metadata_bytes": metadata_bytes,
        "read_only_data_growth_bytes": (
            sections[".rodata"]["bytes"] - baseline_sections[".rodata"]["bytes"]
        ),
    }


def inspect_runtime(elf: Path, baseline_elf: Path, *, nm: str, size_tool: str,
                    metadata_bytes: int = METADATA_BYTES) -> dict[str, Any]:
    elf = elf.resolve()
    baseline_elf = baseline_elf.resolve()
    symbols_text = subprocess.check_output([nm, "-S", "-n", str(elf)], text=True)
    symbols = _symbols(symbols_text)
    symbol_sizes = _symbol_sizes(symbols_text)
    sections = _size_sections(elf, size_tool)
    baseline_sections = _size_sections(baseline_elf, size_tool)
    static = validate_runtime_layout(
        symbols, symbol_sizes, sections, baseline_sections,
        metadata_bytes=metadata_bytes)
    base_map = inspect_elf(elf, nm)
    issues = list(static["issues"])
    if base_map.get("result") != "PASS":
        issues.extend(base_map.get("issues", ["base RAWBURST map validation failed"]))
    return {
        "schema": "sdr8266-rawburst-bank-runtime-map/1",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-LAYOUT",
        "result": "PASS" if not issues else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elf_file": elf.as_posix(),
        "elf_sha256": _sha256(elf.read_bytes()),
        "baseline_elf_file": baseline_elf.as_posix(),
        "baseline_elf_sha256": _sha256(baseline_elf.read_bytes()),
        "base_rawburst_map_result": base_map.get("result"),
        "geometry_validation": static,
        "issues": issues,
        "runtime_heap_measurement": "NOT-RUN; target INFO heap_free is required",
        "target_execution": "NOT-RUN",
        "physical_execution": "NOT-RUN",
        "scope": (
            "Static ELF geometry and section-size comparison against the same-source, "
            "bank-runtime-disabled target. The .rodata increase is recorded separately "
            f"from the {metadata_bytes}-byte bank metadata BSS growth."
        ),
    }


def _toolchain_binary(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    suffix = ".exe" if sys.platform == "win32" else ""
    candidate = (Path.home() / ".platformio" / "packages" / "toolchain-xtensa" /
                 "bin" / f"{name}{suffix}")
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError(f"could not find {name}; use --{name.replace('xtensa-lx106-elf-', '')}")


def _sha256(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest().upper()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--baseline-elf", type=Path, required=True)
    parser.add_argument("--nm")
    parser.add_argument("--size")
    parser.add_argument("--metadata-bytes", type=int, choices=(512, 640), default=512,
                        help="exact metadata buffer size for the selected firmware profile")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = inspect_runtime(
            args.elf, args.baseline_elf,
            nm=args.nm or _toolchain_binary("xtensa-lx106-elf-nm"),
            size_tool=args.size or _toolchain_binary("xtensa-lx106-elf-size"),
            metadata_bytes=args.metadata_bytes,
        )
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    encoded = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded, encoding="utf-8", newline="\n")
    print(encoded, end="")
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
