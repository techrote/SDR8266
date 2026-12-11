#!/usr/bin/env python3
"""Extract actual compiled state sizes from a source-bound ELF's DWARF.

No target execution and no heap measurement occur. Uses a binutils readelf
executable rather than requiring a third-party Python DWARF package.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

DEFAULT_TYPES = (
    "sri_iq8", "sri_sample_meta", "sri_spectrum", "sri_channel",
    "sri_multistage", "sri_graph_channel_output", "sri_observer", "sri_graph",
    "sri_band_measurement",
    "sri_signal_fast", "sri_signal_quantizer",
    "sri_tasks_context", "sri_tasks_report", "sri_sample_slot",
    "StaticTask_t", "StaticEventGroup_t", "StackType_t", "run_state",
)


def dwarf_sizes(text: str, names: list[str]) -> dict[str, dict]:
    entries: dict[int, dict] = {}
    for chunk in re.split(r"\n(?= <\d+><[0-9a-f]+>:)", text):
        header = re.match(r" <\d+><([0-9a-f]+)>:.*\((DW_TAG_\w+)\)", chunk)
        if not header:
            continue
        name = re.search(r"DW_AT_name\s*:\s*(.*)", chunk)
        size = re.search(r"DW_AT_byte_size\s*:\s*(\d+)", chunk)
        target = re.search(r"DW_AT_type\s*:\s*<0x([0-9a-f]+)>", chunk)
        entries[int(header[1], 16)] = {
            "tag": header[2],
            "name": name[1].rsplit(": ", 1)[-1] if name else None,
            "size": int(size[1]) if size else None,
            "type": int(target[1], 16) if target else None,
        }

    def resolve(entry: dict) -> int | None:
        visited: set[int] = set()
        while entry["size"] is None:
            target = entry["type"]
            if target in visited or target not in entries:
                return None
            visited.add(target)
            entry = entries[target]
        return entry["size"]

    output = {}
    for name in names:
        matches = [entry for entry in entries.values() if entry["name"] == name
                   and entry["tag"] in {"DW_TAG_typedef", "DW_TAG_structure_type"}]
        sizes = sorted({size for entry in matches if (size := resolve(entry)) is not None})
        output[name] = {
            "status": "CONSISTENT" if len(sizes) == 1 else "NOT_FOUND" if not sizes else "CONFLICT",
            "bytes": sizes[0] if len(sizes) == 1 else None,
            "all_observed_sizes": sizes,
            "matching_declarations": len(matches),
        }
    return output


def inspect(elf: Path, receipt: Path | None, readelf: str, names: list[str]) -> dict:
    data = elf.read_bytes()
    if len(data) < 20 or data[:4] != b"\x7fELF" or data[4] not in (1, 2) or data[5] not in (1, 2):
        raise ValueError("Not a supported ELF header")
    digest = hashlib.sha256(data).hexdigest()
    source = tree = None
    if receipt:
        manifest = json.loads(receipt.read_text(encoding="utf-8"))
        expected = manifest["files"][elf.name]["sha256"]
        if digest != expected:
            raise ValueError("ELF SHA-256 does not match the supplied receipt")
        source, tree = manifest["source_commit"], manifest["source_tree"]
    result = subprocess.run([readelf, "--debug-dump=info", str(elf)], check=True,
                            capture_output=True, text=True, encoding="utf-8")
    return {
        "schema": "sri-target-types/1",
        "classification": "COMPILED_TYPE_SIZE_ONLY",
        "source_commit": source,
        "source_tree": tree,
        "elf_sha256": digest,
        "elf_class_bits": 32 if data[4] == 1 else 64,
        "elf_machine": int.from_bytes(data[18:20], "little" if data[5] == 1 else "big"),
        "types": dwarf_sizes(result.stdout, names),
        "target_execution": "NOT_RUN_BY_THIS_TOOL",
        "dynamic_heap_peak": "NOT_MEASURED",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--readelf", default="readelf")
    parser.add_argument("--types", nargs="+", default=list(DEFAULT_TYPES))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = inspect(args.elf, args.receipt, args.readelf, args.types)
    text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    if any(item["status"] == "CONFLICT" for item in result["types"].values()):
        raise SystemExit("Conflicting compiled type declarations; inspect source/ABI")


if __name__ == "__main__":
    main()
