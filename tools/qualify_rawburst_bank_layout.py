#!/usr/bin/env python3
"""Check the compile-only RAW32 sparse-bank storage geometry in a linked ELF."""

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

try:
    from .qualify_rawburst_map import _symbol_sizes, _symbols, inspect_elf as inspect_base_map
except ImportError:  # Direct execution from the repository's tools directory.
    from qualify_rawburst_map import _symbol_sizes, _symbols, inspect_elf as inspect_base_map

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x3FFE8000
CAPTURE_SAMPLES = 2048
GUARD_WORDS = 16
GUARD_BYTES = GUARD_WORDS * 4
CAPTURE_BYTES = CAPTURE_SAMPLES * 4
STORAGE_BYTES = CAPTURE_BYTES + GUARD_BYTES
SCRATCH_SAMPLES = 64
BANK_RECORDS = 31
BANK_SAMPLES_PER_RECORD = 64
BANK_PAYLOAD_WORDS = BANK_RECORDS * BANK_SAMPLES_PER_RECORD
METADATA_BYTES_PER_RECORD = 16
LAYOUTS = ("31x64-scratch64", "32x64-direct")
SAVED_SYMBOL = "sdr8266_raw_saved_words"
META_SYMBOL = "sdr8266_zz_bank_candidate_metadata"
DEFAULT_BASELINE_MAP = ROOT / "evidence" / "build" / "rawburst-memory-map-0.1.9-bank-layout-candidate-baseline.json"


def _address(value: str) -> int:
    try:
        return int(value, 0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid map address {value!r}") from exc


def candidate_geometry(layout: str = "31x64-scratch64") -> dict[str, int | str]:
    if layout not in LAYOUTS:
        raise ValueError("layout must be 31x64-scratch64 or 32x64-direct")
    records = 31 if layout == "31x64-scratch64" else 32
    scratch = SCRATCH_SAMPLES if layout == "31x64-scratch64" else 0
    payload_words = records * BANK_SAMPLES_PER_RECORD
    metadata_bytes = records * METADATA_BYTES_PER_RECORD
    used_words = scratch + payload_words
    if used_words != CAPTURE_SAMPLES:
        raise ValueError(f"{layout} does not fit the 2,048-word saved buffer")
    if metadata_bytes != (496 if records == 31 else 512):
        raise ValueError(f"{layout} metadata byte count changed")
    return {
        "layout_variant": layout,
        "copy_layout_intent": (
            "64-word scratch plus 31 payload slots"
            if layout == "31x64-scratch64"
            else "32 final-destination slots; a direct-to-destination helper is not implemented"
        ),
        "scratch_samples": scratch,
        "records": records,
        "samples_per_record": BANK_SAMPLES_PER_RECORD,
        "payload_words": payload_words,
        "used_words": used_words,
        "saved_buffer_words": CAPTURE_SAMPLES,
        "saved_buffer_bytes": CAPTURE_BYTES,
        "metadata_bytes_per_record": METADATA_BYTES_PER_RECORD,
        "metadata_bytes_total": metadata_bytes,
        "hardware_guard_words": GUARD_WORDS,
        "hardware_guard_bytes": GUARD_BYTES,
    }


def validate_candidate_symbols(symbols: dict[str, int], sizes: dict[str, int],
                               baseline_map: dict[str, Any], *,
                               layout: str = "31x64-scratch64") -> dict[str, Any]:
    """Validate exact symbol placement and growth against the pinned 0.1.9 map."""
    geometry = candidate_geometry(layout)
    metadata_bytes = int(geometry["metadata_bytes_total"])
    required = (
        "_data_start", "sdr8266_raw_capture_storage", "_bss_start",
        SAVED_SYMBOL, META_SYMBOL, "_bss_end", "_heap_start",
    )
    missing = [name for name in required if name not in symbols]
    if missing:
        raise ValueError("ELF is missing bank-layout symbols: " + ", ".join(missing))

    issues: list[str] = []
    data_start = symbols["_data_start"]
    capture_start = symbols["sdr8266_raw_capture_storage"]
    bss_start = symbols["_bss_start"]
    saved_start = symbols[SAVED_SYMBOL]
    metadata_start = symbols[META_SYMBOL]
    bss_end = symbols["_bss_end"]
    heap_start = symbols["_heap_start"]
    saved_end = saved_start + CAPTURE_BYTES
    metadata_end = metadata_start + metadata_bytes

    baseline_symbols = baseline_map.get("symbols")
    if not isinstance(baseline_symbols, dict):
        raise ValueError("baseline map receipt lacks its symbol table")
    if baseline_map.get("result") != "PASS":
        raise ValueError("baseline 0.1.9 map receipt does not PASS")
    try:
        baseline_bss_end = _address(baseline_symbols["_bss_end"])
    except (KeyError, ValueError) as exc:
        raise ValueError("baseline map receipt has no valid _bss_end") from exc

    if data_start != BASE or capture_start != BASE:
        issues.append("capture object is not at the pinned 0x3FFE8000 data base")
    if sizes.get("sdr8266_raw_capture_storage") != STORAGE_BYTES:
        issues.append("capture storage is not 8,192 samples plus the exact 64-byte guard")
    if bss_start < BASE + STORAGE_BYTES:
        issues.append(".bss begins before the capture buffer and guard end")
    if sizes.get(SAVED_SYMBOL) != CAPTURE_BYTES:
        issues.append("saved-word buffer is not exactly 2,048 32-bit words")
    if sizes.get(META_SYMBOL) != metadata_bytes:
        issues.append(
            f"metadata is not exactly {geometry['records']} records of 16 bytes"
        )
    if saved_start < bss_start or saved_end > bss_end:
        issues.append("saved-word buffer is not fully inside .bss")
    if metadata_start < bss_start or metadata_end > bss_end:
        issues.append("metadata array is not fully inside .bss")
    if max(saved_start, metadata_start) < min(saved_end, metadata_end):
        issues.append("metadata array overlaps the saved-word buffer")
    if heap_start != bss_end:
        issues.append("heap start does not match the end of .bss")
    if any(value & 3 for value in (saved_start, saved_end, metadata_start, metadata_end)):
        issues.append("saved-word or metadata storage is not 32-bit aligned")

    bss_growth = bss_end - baseline_bss_end
    if bss_growth != metadata_bytes:
        issues.append(
            f"candidate .bss growth is {bss_growth} bytes; expected {metadata_bytes}"
        )

    return {
        "result": "PASS" if not issues else "FAIL",
        "issues": issues,
        "geometry": geometry,
        "symbols": {
            "_data_start": f"0x{data_start:08X}",
            "sdr8266_raw_capture_storage": f"0x{capture_start:08X}",
            "capture_samples_end_exclusive": f"0x{BASE + CAPTURE_BYTES:08X}",
            "guard_start": f"0x{BASE + CAPTURE_BYTES:08X}",
            "guard_end_exclusive": f"0x{BASE + STORAGE_BYTES:08X}",
            "_bss_start": f"0x{bss_start:08X}",
            SAVED_SYMBOL: f"0x{saved_start:08X}",
            "saved_end_exclusive": f"0x{saved_end:08X}",
            META_SYMBOL: f"0x{metadata_start:08X}",
            "metadata_end_exclusive": f"0x{metadata_end:08X}",
            "_bss_end": f"0x{bss_end:08X}",
            "_heap_start": f"0x{heap_start:08X}",
        },
        "bss_growth_bytes": bss_growth,
        "checks": {
            "saved_buffer_exact_fit_for_selected_geometry":
                geometry["used_words"] == geometry["saved_buffer_words"],
            "capture_base_and_guard_unchanged": (
                data_start == BASE and capture_start == BASE and
                sizes.get("sdr8266_raw_capture_storage") == STORAGE_BYTES and
                bss_start >= BASE + STORAGE_BYTES
            ),
            "saved_buffer_size_and_placement": (
                sizes.get(SAVED_SYMBOL) == CAPTURE_BYTES and
                saved_start >= bss_start and saved_end <= bss_end
            ),
            "metadata_exact_size_and_placement": (
                sizes.get(META_SYMBOL) == metadata_bytes and
                metadata_start >= bss_start and metadata_end <= bss_end
            ),
            "saved_and_metadata_do_not_overlap":
                max(saved_start, metadata_start) >= min(saved_end, metadata_end),
            "bss_growth_is_metadata_only": bss_growth == metadata_bytes,
            "heap_starts_at_bss_end": heap_start == bss_end,
        },
        "baseline_bss_end": f"0x{baseline_bss_end:08X}",
    }


def _nm_path(explicit: str | None) -> str:
    if explicit:
        return explicit
    found = shutil.which("xtensa-lx106-elf-nm")
    if found:
        return found
    suffix = ".exe" if sys.platform == "win32" else ""
    candidates = (
        Path.home() / ".platformio" / "packages" / "toolchain-xtensa" / "bin" /
        f"xtensa-lx106-elf-nm{suffix}",
    )
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        raise RuntimeError("xtensa-lx106-elf-nm not found; install the pinned PlatformIO toolchain")
    return str(path)


def inspect_candidate(elf: Path, baseline_map_path: Path, *,
                      layout: str = "31x64-scratch64",
                      nm: str | None = None) -> dict[str, Any]:
    nm_executable = _nm_path(nm)
    base_map = inspect_base_map(elf, nm_executable)
    baseline_bytes = baseline_map_path.read_bytes()
    baseline_map = json.loads(baseline_bytes.decode("utf-8"))
    output = subprocess.check_output(
        [nm_executable, "-S", "-n", str(elf)], text=True,
    )
    validation = validate_candidate_symbols(
        _symbols(output), _symbol_sizes(output), baseline_map, layout=layout,
    )
    issues = list(validation["issues"])
    if base_map.get("result") != "PASS":
        issues.extend(base_map.get("issues", ["baseline rawburst map checks failed"]))
    return {
        "schema": "sdr8266-rawburst019-bank-layout-map/2",
        "mission": "SDR8266-RX-001",
        "claim_class": "TARGET-LAYOUT",
        "result": "PASS" if not issues else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "elf_file": elf.as_posix(),
        "elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest().upper(),
        "baseline_map_file": baseline_map_path.as_posix(),
        "baseline_map_sha256": hashlib.sha256(baseline_bytes).hexdigest().upper(),
        "baseline_map_elf_sha256": baseline_map.get("elf_sha256"),
        "base_rawburst_layout_result": base_map.get("result"),
        "layout_variant": layout,
        "geometry_validation": validation,
        "issues": issues,
        "runtime_heap_measurement": "NOT-RUN; static ELF map does not establish free heap",
        "runtime_bank": "NOT-IMPLEMENTED",
        "physical_execution": "NOT-RUN",
        "scope": (
            "Compile-time geometry and linked ELF placement only. This target adds no bank command, "
            "does not alter capture/radio lifecycle, and must not be flashed."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--baseline-map", type=Path, default=DEFAULT_BASELINE_MAP)
    parser.add_argument("--nm", help="explicit xtensa-lx106-elf-nm executable")
    parser.add_argument("--layout", choices=LAYOUTS, default=LAYOUTS[0])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = inspect_candidate(args.elf, args.baseline_map,
                                   layout=args.layout, nm=args.nm)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError,
            json.JSONDecodeError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    print(rendered)
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
