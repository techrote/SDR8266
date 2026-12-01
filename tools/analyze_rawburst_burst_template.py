#!/usr/bin/env python3
"""Run the offline 4x10 ms RAW32 bank template score study."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.burst_template import (  # noqa: E402
    SIMULATION_BANKS_PER_CLASS,
    SIMULATION_SEED,
    analyze_burst_template,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Score a fixed 4x10 ms pulse template against synthetic RAW32 banks."
    )
    parser.add_argument("--repo-root", type=Path, default=ROOT,
                        help="repository containing the exact TX021 evidence (default: this checkout)")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "evidence/derived/tx021-burst-template-score-20261201.json")
    parser.add_argument("--seed", type=int, default=SIMULATION_SEED)
    parser.add_argument("--banks-per-class", type=int, default=SIMULATION_BANKS_PER_CLASS)
    parser.add_argument("--force", action="store_true",
                        help="replace an existing derived receipt")
    args = parser.parse_args()

    output_path = args.output.resolve()
    if output_path.exists() and not args.force:
        parser.error(f"refusing to replace existing output: {output_path}; pass --force")
    result = analyze_burst_template(
        args.repo_root,
        simulation_seed=args.seed,
        banks_per_class=args.banks_per_class,
    )
    data = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(data)
    print(json.dumps({
        "result": result["result"],
        "output": str(output_path),
        "row_counts": result["candidate_bank"]["row_counts_compared"],
        "score_gate_r": result["candidate_bank"]["fixed_score_gate_r"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
