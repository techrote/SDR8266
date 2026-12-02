#!/usr/bin/env python3
"""Replay fixed-size signed-10 q windows from the retained TX021 RAW32 run."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "python"))

from sdr8266.tx021_fixed_window_study import (  # noqa: E402
    DEFAULT_PLAN,
    DEFAULT_RUN_ORDER,
    analyze_tx021_fixed_window_study,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Integrity-check TX021 RAW32 captures and replay nested fixed windows."
    )
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--run-order", type=Path, default=DEFAULT_RUN_ORDER)
    parser.add_argument(
        "--output", type=Path,
        default=Path("evidence/derived/tx021-fixed-window-study-20261202.json"),
        help="new derived JSON receipt; an existing file is never overwritten",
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

    report = analyze_tx021_fixed_window_study(
        repo_root=root, plan_path=args.plan, run_order_path=args.run_order,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({
        "result": report["result"],
        "disposition": report["disposition"],
        "capture_count": report["input_validation"]["capture_count"],
        "candidate_window_size_samples": report[
            "candidate_window_assessment"]["candidate_window_size_samples"],
        "output": output.relative_to(root).as_posix(),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
