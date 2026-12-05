#!/usr/bin/env python3
"""Finalize a frozen IQ_EST source-association-002 session offline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "python"))


def _write_blocked(output: Path, session: Path, error: Exception) -> dict[str, Any] | None:
    output = output.resolve()
    if output.exists() or not output.parent.is_dir():
        return None
    message = f"{type(error).__name__}: {error}".replace(str(ROOT), "<repository>")
    result = {
        "schema": "sdr8266-iqest-source-association-002-result-v1",
        "experiment": "IQEST-SOURCE-ASSOCIATION-002",
        "claim_class": "CONTROLLED-SOURCE-ASSOCIATION-IN-ESTIMATOR-CODE",
        "result": "INCONCLUSIVE",
        "scientific_result": "NOT-RUN",
        "acquisition_integrity": "NOT-RUN",
        "source_state_integrity": "NOT-RUN",
        "restoration_integrity": "NOT-RUN",
        "final_radio_off": "NOT-RUN",
        "session_file": session.name,
        "failure": message,
        "scope": "No scientific score was run because the source freeze or finalizer input envelope could not be verified.",
    }
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-restoration", type=Path)
    parser.add_argument("--receiver-restoration", type=Path)
    parser.add_argument("--candidate-role-preflight", type=Path)
    parser.add_argument("--final-state", type=Path)
    parser.add_argument("--plan", type=Path,
                        default=ROOT / "research/iqest-source-association-002/plan.json")
    args = parser.parse_args()
    if args.output.resolve().parent != args.session.resolve().parent:
        parser.error("finalization receipt must be written beside the session")
    try:
        from tools import freeze_iqest_source_association_002 as protocol_freeze

        protocol_freeze.verify_freeze(ROOT)
        from sdr8266.iqest_source_association_002_finalizer import write_final_result

        result = write_final_result(
            args.session, args.output, args.source_restoration,
            args.receiver_restoration, args.candidate_role_preflight,
            args.final_state, args.plan,
        )
    except Exception as exc:
        result = _write_blocked(args.output, args.session, exc)
        if result is None:
            print(f"finalization failed; no receipt written: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") in {"PASS", "FAIL", "INCONCLUSIVE"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
