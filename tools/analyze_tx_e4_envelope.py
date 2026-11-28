#!/usr/bin/env python3
"""Create a checksum-verified E4 envelope receipt from a TX comparison."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.txanalysis import analyze_tx_e4_envelope  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comparison_json", type=Path,
                        help="fixed-profile comparison receipt that links RX captures")
    parser.add_argument("--repository-root", type=Path, default=ROOT,
                        help="root for repository-relative capture links")
    parser.add_argument("--window-ms", type=float, default=1.0,
                        help="non-overlapping E4 mean window in milliseconds (default: 1)")
    parser.add_argument("--baseline-percentile", type=float, default=99.0,
                        help="pooled baseline percentile threshold (default: 99)")
    parser.add_argument("--conservative-multiplier", type=float, default=3.0,
                        help="additional threshold multiple for a conservative screen")
    parser.add_argument("--output", type=Path,
                        help="analysis receipt; defaults beside the comparison report")
    args = parser.parse_args()

    receipt = analyze_tx_e4_envelope(
        args.comparison_json,
        repository_root=args.repository_root,
        window_ms=args.window_ms,
        baseline_percentile=args.baseline_percentile,
        conservative_multiplier=args.conservative_multiplier,
    )
    output = args.output or args.comparison_json.with_name(
        args.comparison_json.stem + ".e4-envelope.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": receipt["result"],
        "waveform_disposition": receipt["summary"]["waveform_disposition"],
        "active_segment_counts": receipt["summary"]["active_long_segment_counts"],
        "output": str(output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
