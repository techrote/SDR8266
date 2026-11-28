#!/usr/bin/env python3
"""Reproduce the signed RX/TX PLL offset summary from saved ESP8266 captures."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txanalysis import analyze_pll_offset_screen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--center", type=Path,
                        help="center-control comparison JSON")
    parser.add_argument("--rx-minus4", type=Path,
                        help="RX -4-unit comparison JSON")
    parser.add_argument("--rx-plus4", type=Path,
                        help="RX +4-unit comparison JSON")
    parser.add_argument("--tx-minus4", type=Path,
                        help="TX -4-unit comparison JSON")
    parser.add_argument("--tx-plus4", type=Path,
                        help="TX +4-unit comparison JSON")
    parser.add_argument("--manifest", type=Path, help="historical Git-blob archive manifest")
    parser.add_argument("--output", type=Path,
                        help="optional derived JSON receipt (refuses to overwrite)")
    args = parser.parse_args()
    comparison_files = {
        "center": args.center,
        "rx_minus4": args.rx_minus4,
        "rx_plus4": args.rx_plus4,
        "tx_minus4": args.tx_minus4,
        "tx_plus4": args.tx_plus4,
    }
    try:
        archive = None
        if args.manifest:
            manifest_path = args.manifest if args.manifest.is_absolute() else ROOT / args.manifest
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("schema") != "sdr8266-pll-archive-v1":
                raise ValueError("unsupported archive manifest")
            archive = manifest["git_blob_sha1"]
            if all(value is None for value in comparison_files.values()):
                comparison_files = manifest["comparison_files"]
            elif {key: str(value).replace("\\", "/") for key, value in comparison_files.items()} != manifest["comparison_files"]:
                raise ValueError("comparison arguments do not match the historical archive")
        if any(value is None for value in comparison_files.values()):
            raise ValueError("all five comparison paths or a historical manifest are required")
        receipt = analyze_pll_offset_screen(comparison_files, repository_root=ROOT, archive=archive)
        if args.manifest:
            receipt["archive_source_commit"] = manifest["source_commit"]
            receipt["archive_source_tree"] = manifest["source_tree"]
        if args.output:
            output = args.output if args.output.is_absolute() else ROOT / args.output
            if output.exists():
                raise FileExistsError(f"refusing to overwrite existing output: {output}")
            receipt["receipt_file"] = output.resolve().relative_to(ROOT).as_posix()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n",
                              encoding="utf-8")
    except Exception as exc:
        print(json.dumps({
            "claim_class": "DERIVED_FROM_PHYSICAL_CAPTURE",
            "result": "FAIL",
            "failure": {"type": type(exc).__name__, "message": str(exc)},
        }, indent=2, sort_keys=True))
        return 2
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
