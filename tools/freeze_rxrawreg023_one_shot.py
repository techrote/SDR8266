#!/usr/bin/env python3
"""Freeze or verify the RX raw-register 0.2.3 one-shot method and CI gate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxrawreg023_freeze import (  # noqa: E402
    FREEZE_PATH,
    make_freeze,
    verify_execution_prerequisites,
    verify_freeze,
    write_freeze,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--write-freeze", action="store_true",
                       help="write a new freeze from the current clean committed source tree")
    modes.add_argument("--refresh-freeze", action="store_true",
                       help="refresh source pins while refusing any change to the frozen plan")
    modes.add_argument("--verify", action="store_true",
                       help="verify committed source, candidate, restore, and plan pins")
    modes.add_argument("--verify-execution", action="store_true",
                       help="also require a passing exact-HEAD hosted CI receipt")
    parser.add_argument("--freeze", type=Path, default=FREEZE_PATH,
                        help="repository-relative source-freeze JSON path")
    parser.add_argument("--ci-qualification", type=Path,
                        help="required by --verify-execution; receipt exported from exact-head runs")
    parser.add_argument("--expected-head",
                        help="optional exact commit expected by the invoking physical tool")
    args = parser.parse_args()
    try:
        if args.write_freeze:
            result = write_freeze(freeze_path=args.freeze)
        elif args.refresh_freeze:
            result = write_freeze(refresh=True, freeze_path=args.freeze)
        elif args.verify:
            if args.ci_qualification:
                parser.error("use --verify-execution when supplying --ci-qualification")
            result = verify_freeze(freeze_path=args.freeze)
        else:
            if args.ci_qualification is None:
                parser.error("--verify-execution requires --ci-qualification")
            result = verify_execution_prerequisites(
                args.freeze, args.ci_qualification,
                expected_head=args.expected_head,
            )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
