#!/usr/bin/env python3
"""Execute the frozen 24-row A/C TX 0.1.21 matched receiver screen once."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import run_tx021_source_attribution as engine  # noqa: E402
from preregister_tx022_matched_receivers import (  # noqa: E402
    INSTALL_SCHEMA,
    RESTORE_SCHEMA,
    RUN_SCHEMA,
    validate_plan,
)


def run_campaign(preregistration_path: Path, *,
                 allow_bounded_active: bool = False,
                 operations: Any = None) -> dict[str, Any]:
    """Reuse the audited TX021 hardware state machine with TX022 receipts."""
    if allow_bounded_active is not True:
        # Preserve the shared runner's first-action fail-closed gate.
        return engine.run_campaign(
            preregistration_path,
            allow_bounded_active=False,
            operations=operations,
        )
    plan_path = Path(preregistration_path).resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    validate_plan(plan_path, plan)
    verification_path = (ROOT / plan["outputs"]["verification"]).resolve()
    try:
        verification_path.relative_to(ROOT.resolve())
        verification_path.relative_to((ROOT / plan["outputs"]["root"]).resolve())
    except ValueError as exc:
        raise ValueError("planned independent-verification output escapes its campaign root") from exc
    if verification_path.exists():
        raise FileExistsError(f"refusing to overwrite verification receipt: {verification_path}")
    old = (engine.validate_plan, engine.RUN_SCHEMA,
           engine.INSTALL_SCHEMA, engine.RESTORE_SCHEMA)
    engine.validate_plan = validate_plan
    engine.RUN_SCHEMA = RUN_SCHEMA
    engine.INSTALL_SCHEMA = INSTALL_SCHEMA
    engine.RESTORE_SCHEMA = RESTORE_SCHEMA
    try:
        return engine.run_campaign(
            preregistration_path,
            allow_bounded_active=allow_bounded_active,
            operations=operations,
        )
    finally:
        (engine.validate_plan, engine.RUN_SCHEMA,
         engine.INSTALL_SCHEMA, engine.RESTORE_SCHEMA) = old


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument(
        "--allow-bounded-active", action="store_true", default=False,
        help="explicitly authorize the eight frozen 30 ms channel-1 source windows")
    args = parser.parse_args()
    try:
        receipt = run_campaign(
            args.preregistration,
            allow_bounded_active=args.allow_bounded_active,
        )
    except (OSError, KeyError, TypeError, ValueError, PermissionError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
