#!/usr/bin/env python3
"""Finalize the RXRAWREG-023 one-shot capture and restoration evidence offline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_SOURCE = ROOT / "python"
if str(PYTHON_SOURCE) not in sys.path:
    sys.path.insert(0, str(PYTHON_SOURCE))

from sdr8266.rxrawreg023_finalizer import finalize_one_shot


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True,
                        help="single .capture.json receipt with adjacent .s26wire")
    parser.add_argument("--replay", type=Path, required=True,
                        help="independent offline replay receipt")
    parser.add_argument("--analysis", type=Path, required=True,
                        help="fixed one-shot analysis output")
    parser.add_argument("--candidate-build-receipt", type=Path,
                        help="pinned RX 0.2.3 build receipt")
    parser.add_argument("--candidate-flash-receipt", type=Path, required=True,
                        help="Board C exact candidate-image readback receipt")
    parser.add_argument("--baseline-preflight", type=Path, required=True,
                        help="fresh initial Board A/B/C identity and radio-off receipt")
    parser.add_argument("--restoration", type=Path, required=True,
                        help="Board C rawburst .15 restoration/readback receipt")
    parser.add_argument("--candidate-role-preflight", type=Path,
                        help="fresh Board A/B/C candidate-role off-state receipt (required in normal mode)")
    parser.add_argument("--rom-identity", type=Path, required=True,
                        help="hashed Board C ROM identity receipt used by restoration")
    parser.add_argument("--final-state", type=Path, required=True,
                        help="fresh final Board A/B/C identity and radio-off receipt")
    parser.add_argument("--output", type=Path, required=True,
                        help="new finalization JSON beside the capture bundle")
    args = parser.parse_args()
    kwargs = {
        "capture_path": args.capture,
        "replay_path": args.replay,
        "analysis_path": args.analysis,
        "candidate_flash_receipt_path": args.candidate_flash_receipt,
        "baseline_preflight_path": args.baseline_preflight,
        "restoration_path": args.restoration,
        "candidate_role_preflight_path": args.candidate_role_preflight,
        "rom_identity_path": args.rom_identity,
        "final_state_path": args.final_state,
        "output_path": args.output,
    }
    if args.candidate_build_receipt is not None:
        kwargs["candidate_build_receipt_path"] = args.candidate_build_receipt
    try:
        result = finalize_one_shot(**kwargs)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
