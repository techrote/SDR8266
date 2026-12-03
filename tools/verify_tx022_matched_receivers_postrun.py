#!/usr/bin/env python3
"""Run the frozen TX022 verifier with its pinned TX021 helper module bridged."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import analyze_tx022_matched_receivers as campaign_analyzer  # noqa: E402
import verify_tx022_matched_receivers as frozen_verifier  # noqa: E402
from preregister_tx021_source_attribution import _read_json, _sha256  # noqa: E402
from sdr8266 import tx021analysis  # noqa: E402


def _install_tx021_core_helpers() -> None:
    """Bridge helpers from their pinned package to the frozen verifier's alias."""
    helper_module = campaign_analyzer.tx021_analyzer
    helper_module._validate_campaign_binding = tx021analysis._validate_campaign_binding
    helper_module._failed_capture_attempt = tx021analysis._failed_capture_attempt


def verify_with_context(run_order_path: Path, analysis_path: Path) -> dict[str, Any]:
    run_path = Path(run_order_path).resolve()
    analysis_file = Path(analysis_path).resolve()
    run = _read_json(run_path)
    plan_path = (ROOT / run["preregistration_file"]).resolve()
    plan = _read_json(plan_path)
    root = (ROOT / plan["outputs"]["root"]).resolve()
    context_path = root / "verification-context.json"
    if context_path.exists():
        raise FileExistsError(f"refusing to overwrite postrun verification context: {context_path}")

    _install_tx021_core_helpers()
    verification = frozen_verifier.verify(run_path, analysis_file)
    verification_path = (ROOT / verification["verification_file"]).resolve()
    context = {
        "schema": "sdr8266-tx022-verification-context/1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": verification["result"],
        "hardware_io": False,
        "original_frozen_verifier_attempt": {
            "result": "FAIL",
            "command": "py tools/verify_tx022_matched_receivers.py --run-order <run-order> --analysis <analysis> --output <independent-verification>",
            "exception": "AttributeError: module 'analyze_tx021_source_attribution' has no attribute '_validate_campaign_binding'",
            "callsite": "tools/verify_tx022_matched_receivers.py:158",
            "cause": "The frozen verifier looked up TX021 row helpers on the CLI analyzer module; their pinned definitions are in python/sdr8266/tx021analysis.py.",
        },
        "compatibility_bridge": {
            "mode": "in-memory module aliases; no frozen source or plan was modified",
            "helpers": {
                "_validate_campaign_binding": "python/sdr8266/tx021analysis.py",
                "_failed_capture_attempt": "python/sdr8266/tx021analysis.py",
            },
            "frozen_verifier_source": "tools/verify_tx022_matched_receivers.py",
        },
        "frozen_preregistration_sha256": _sha256(plan_path),
        "run_order_sha256": _sha256(run_path),
        "analysis_sha256": _sha256(analysis_file),
        "verification_file": verification_path.relative_to(ROOT).as_posix(),
        "verification_sha256": _sha256(verification_path),
        "frozen_verifier_sha256": _sha256(ROOT / "tools/verify_tx022_matched_receivers.py"),
        "tx021_helper_source_sha256": _sha256(ROOT / "python/sdr8266/tx021analysis.py"),
        "postrun_driver_sha256": _sha256(Path(__file__).resolve()),
        "validator_scope": verification["validator_provenance"],
    }
    context_path.write_text(json.dumps(context, indent=2, sort_keys=True,
                                       allow_nan=False) + "\n",
                            encoding="utf-8", newline="\n")
    return {"verification": verification, "context": context,
            "context_file": context_path.relative_to(ROOT).as_posix()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--analysis", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify_with_context(args.run_order, args.analysis)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    verification = result["verification"]
    print(json.dumps({
        "result": verification["result"],
        "campaign_result": verification["campaign_result"],
        "verified_integrity_capture_count": verification["verified_integrity_capture_count"],
        "verification_file": verification["verification_file"],
        "context_file": result["context_file"],
    }, indent=2, sort_keys=True))
    return 0 if verification["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
