#!/usr/bin/env python3
"""Run the frozen randomized source-on/off-sham Board B/C capture session."""

from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port-a", required=True, help="freshly mapped Board A CH340 locator")
    parser.add_argument("--port-b", required=True, help="freshly mapped Board B CH340 locator")
    parser.add_argument("--port-c", required=True, help="freshly mapped Board C CH340 locator")
    parser.add_argument("--preflight", type=Path, required=True,
                        help="fresh all-off A/B/C preflight after the pinned TX image install")
    parser.add_argument("--tx-flash-receipt", type=Path, required=True,
                        help="Board B TX 0.1.19 exact readback receipt")
    parser.add_argument("--rx-flash-receipt", type=Path, required=True,
                        help="Board C rawreg160 exact readback receipt")
    parser.add_argument("--source-freeze", type=Path, required=True,
                        help="committed host-source freeze verified before any serial access")
    parser.add_argument("--qualified-head", required=True,
                        help="operator-confirmed full SHA whose required hosted workflows passed; must equal local HEAD")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="new evidence/physical/iqest-source-association-001/session-* directory")
    args = parser.parse_args()
    try:
        # Execute the verifier as a source file before importing the session
        # coordinator or any serial-facing dependency. A failed provenance or
        # exact-head gate must not run target-control imports first.
        gate = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "freeze_iqest_source_association_host.py"),
             "--verify", str(args.source_freeze), "--qualified-head", args.qualified_head],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        if gate.returncode != 0:
            detail = (gate.stderr or gate.stdout).strip()
            parser.error(f"host source freeze verification failed: {detail}")
        # Load this small helper from its verified source bytes, bypassing any
        # ignored __pycache__ entry; then give operation modules a new empty
        # cache namespace so CPython must compile the bytes just verified.
        fresh_bytecode_cache = runpy.run_path(
            str(ROOT / "tools" / "verified_python_imports.py")
        )["fresh_bytecode_cache"]
        with fresh_bytecode_cache():
            sys.path.insert(0, str(ROOT / "python"))
            from sdr8266.iqest_source_association_capture import run_session  # noqa: E402
            receipt = run_session(
                board_a_port=args.port_a,
                board_b_port=args.port_b,
                board_c_port=args.port_c,
                runtime_preflight_path=args.preflight,
                source_flash_receipt_path=args.tx_flash_receipt,
                receiver_flash_receipt_path=args.rx_flash_receipt,
                source_freeze_path=args.source_freeze,
                qualified_head_sha=args.qualified_head,
                output_dir=args.output_dir,
            )
    except Exception as exc:
        parser.error(f"{type(exc).__name__}: {exc}")
    print(json.dumps({
        "result": receipt.get("result"),
        "session_id": receipt.get("session_id"),
        "completed_captures": receipt.get("completed_captures"),
        "planned_captures": receipt.get("planned_captures"),
        "runtime_postrun": receipt.get("runtime_postrun"),
        "failure": receipt.get("failure"),
    }, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "CAPTURE_COMPLETE_REQUIRES_OFFLINE_FINALIZATION_AND_RESTORATION" else 2


if __name__ == "__main__":
    raise SystemExit(main())
