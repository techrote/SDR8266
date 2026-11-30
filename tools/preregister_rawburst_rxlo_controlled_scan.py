#!/usr/bin/env python3
"""Write a frozen, hash-pinned RX-LO source-control screen before hardware."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from run_rawburst_rxlo_controlled_scan import create_preregistration


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="new preregistration JSON path; existing files are never overwritten")
    parser.add_argument("--seed", type=int, default=82661130,
                        help="deterministic schedule seed, recorded in the plan")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output = output.resolve()
    if output.exists():
        parser.error(f"refusing to overwrite preregistration: {output}")
    try:
        plan = create_preregistration(seed=args.seed)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(plan, indent=2, sort_keys=True) + "\n"
    output.write_text(encoded, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(output.read_bytes()).hexdigest().upper()
    print(json.dumps({"result": plan["result"], "output": output.as_posix(),
                      "sha256": digest,
                      "captures": len(plan["method"]["schedule"]),
                      "source_on_events": 12,
                      "seed": args.seed}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
