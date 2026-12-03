#!/usr/bin/env python3
"""Preview the versioned BANK32 A/C receiver-station crossover schedule.

This emits a deterministic design preview only. It is not a frozen physical
plan and cannot authorize a run; a physical runner must bind fresh A/B/C
identity/off preflight, firmware/artifact hashes, placement marks, operator
confirmations, and restoration receipts before execution.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.raw32_longcode_crossover import (  # noqa: E402
    CROSSOVER_SCHEMA,
    STATION_BUNDLE_SCOPE,
    assignment_for_block,
    crossover_contract,
    expected_schedule,
    validate_position_geometry,
)


def _read_geometry(path: Path | None) -> dict[str, dict[str, Any]] | None:
    if path is None:
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read position geometry JSON: {path}") from exc
    return validate_position_geometry(value)


def preview(seed: int, geometry: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    schedule = expected_schedule(seed)
    return {
        "schema": CROSSOVER_SCHEMA,
        "claim_class": "NATIVE-EXECUTED-SCHEDULE-PREVIEW",
        "result": "SCHEDULE-PREVIEW-ONLY",
        "schedule_seed": f"{seed:016X}",
        "contract": crossover_contract(),
        "position_effect_scope": STATION_BUNDLE_SCOPE,
        "position_geometry": geometry,
        "position_geometry_state": "VALIDATED" if geometry is not None else "NOT-PROVIDED",
        "block_assignments": [assignment_for_block(schedule, block)
                              for block in range(1, 9)],
        "schedule": schedule,
        "not_a_physical_plan": True,
        "physical_execution_prerequisites": [
            "fresh fingerprint-bound A/B/C identity and radio-off preflight",
            "exact receiver/source/restore build and image hashes",
            "frozen Board B source setup and P1/P2 receiver-station distance/bearing/height/orientation/cable/local-environment geometry",
            "plan-bound per-block operator confirmation after A/B/C radio-off checks",
            "exact-head hosted qualification for the plan, one-shot runner, analyzer, and independent verifier",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=lambda value: int(value, 0), required=True,
                        help="unsigned 64-bit seed (decimal or 0x-prefixed)")
    parser.add_argument("--positions-json", type=Path,
                        help="optional v2 station geometry JSON with Board B source setup and P1/P2 station records")
    args = parser.parse_args()
    result = preview(args.seed, _read_geometry(args.positions_json))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
