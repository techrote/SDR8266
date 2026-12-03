#!/usr/bin/env python3
"""Read-only verification of a frozen TX 0.1.21 experiment plan."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from preregister_tx021_source_attribution import (  # noqa: E402
    _read_json,
    _sha256,
    validate_plan,
)


def verify(preregistration: Path) -> dict:
    path = Path(preregistration).resolve()
    plan = _read_json(path)
    validate_plan(path, plan)
    return {
        "result": "PASS",
        "schema": plan["schema"],
        "preregistration": path.relative_to(ROOT).as_posix(),
        "sha256": _sha256(path),
        "capture_count": len(plan["schedule"]),
        "bounded_active_events": plan["design"]["active_windows"],
        "physical_activity": False,
        "custom_tx_sent": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = verify(args.preregistration)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
