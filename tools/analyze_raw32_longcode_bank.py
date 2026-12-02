#!/usr/bin/env python3
"""Qualify the fixed matcher synthetically or score one 100 ms RAW32 bank."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "python"))

from sdr8266.raw32_longcode_bank import (  # noqa: E402
    analyze_bank,
    build_synthetic_qualification,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Analyze a future BANK32-0.1.2 100 ms long-code bank or reproduce "
            "its synthetic-only threshold qualification."
        )
    )
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument(
        "--synthetic-qualification", action="store_true",
        help="reproduce the saved synthetic method-qualification receipt",
    )
    parser.add_argument("--payload", type=Path, help="32x64 RAW32 payload (.raw32)")
    parser.add_argument("--metadata", type=Path, help="640-byte synchronized row metadata")
    parser.add_argument("--bank-receipt", type=Path, help="BANK32-0.1.2 capture receipt")
    parser.add_argument(
        "--condition", choices=("source-off", "arm-only", "bounded-active"),
        help="preregistered capture condition",
    )
    parser.add_argument(
        "--source-state", "--source-event", dest="source_state", type=Path,
        help="required versioned Board B safe-state/action receipt for every condition",
    )
    parser.add_argument(
        "--output", type=Path,
        default=Path("evidence/derived/raw32-longcode-bank-synthetic-qualification-20261202.json"),
        help="new JSON receipt; existing outputs are never overwritten",
    )
    args = parser.parse_args()

    root = args.repo_root.resolve()
    output = args.output
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    try:
        output.relative_to(root)
    except ValueError:
        parser.error("output must stay inside the repository root")
    if output.exists():
        parser.error(f"refusing to overwrite existing receipt: {output}")

    if args.synthetic_qualification:
        if any((args.payload, args.metadata, args.bank_receipt,
                args.condition, args.source_state)):
            parser.error("synthetic qualification cannot be combined with a bank capture")
        report = build_synthetic_qualification(repo_root=root)
    else:
        if not all((args.payload, args.metadata, args.bank_receipt,
                    args.condition, args.source_state)):
            parser.error(
                "capture mode requires --payload, --metadata, --bank-receipt, --condition, and --source-state"
            )
        report = analyze_bank(
            args.payload, args.metadata, args.bank_receipt,
            condition=args.condition, source_state_path=args.source_state,
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({
        "result": report["result"],
        "disposition": report.get("disposition", report.get("scientific_disposition")),
        "physical_detection": report.get("physical_detection", "NOT-RUN"),
        "threshold": report.get("metric", {}).get("threshold"),
        "output": output.relative_to(root).as_posix(),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
