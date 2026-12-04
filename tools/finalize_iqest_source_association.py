#!/usr/bin/env python3
"""Verify all bound physical receipts and run the preregistered fixed score."""

from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FREEZE_PATH = ROOT / "research/iqest-source-association-001/host-source-freeze.json"
DEFAULT_PLAN_PATH = ROOT / "research/iqest-source-association-001/plan.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True,
                        help="completed physical session.json")
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN_PATH,
                        help="pinned plan.json; defaults to the tracked method plan")
    parser.add_argument("--output", type=Path, required=True,
                        help="new result JSON path adjacent to session.json")
    args = parser.parse_args()
    try:
        if args.output.resolve().parent != args.session.resolve().parent:
            parser.error("final result must be written alongside the physical session receipts")
        session = json.loads(args.session.read_text(encoding="utf-8"))
        validation = session.get("host_source_freeze_validation")
        qualified_head = (validation.get("qualified_head_sha")
                          if isinstance(validation, dict) else None)
        if (not isinstance(qualified_head, str) or len(qualified_head) != 40
                or any(character not in "0123456789abcdefABCDEF"
                       for character in qualified_head)):
            parser.error("session lacks the full operator-confirmed source qualification head")
        gate = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "freeze_iqest_source_association_host.py"),
             "--verify", str(FREEZE_PATH), "--qualified-head", qualified_head],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if gate.returncode != 0:
            detail = (gate.stderr or gate.stdout).strip()
            parser.error(f"host source freeze verification failed before finalizer import: {detail}")

        # The source gate runs before project imports. Load the cache helper
        # directly from verified source, then isolate bytecode so an ignored
        # stale __pycache__ cannot replace the scorer/finalizer checked above.
        fresh_bytecode_cache = runpy.run_path(
            str(ROOT / "tools" / "verified_python_imports.py")
        )["fresh_bytecode_cache"]
        with fresh_bytecode_cache():
            sys.path.insert(0, str(ROOT / "python"))
            from sdr8266.iqest_source_association_finalizer import write_final_result  # noqa: E402
            result = write_final_result(args.session, args.plan, args.output)
    except Exception as exc:
        parser.error(f"{type(exc).__name__}: {exc}")
    print(json.dumps({
        "result": result.get("result"),
        "scientific_result": result.get("scientific_result"),
        "acquisition_integrity": result.get("acquisition_integrity"),
        "source_state_integrity": result.get("source_state_integrity"),
        "positive_delta_blocks": result.get("positive_delta_blocks"),
        "median_active_minus_bracketed_off_code2": result.get("median_active_minus_bracketed_off_code2"),
        "median_absolute_sham_center_delta_code2": result.get("median_absolute_sham_center_delta_code2"),
        "median_effect_control_ratio": result.get("median_effect_control_ratio"),
    }, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
