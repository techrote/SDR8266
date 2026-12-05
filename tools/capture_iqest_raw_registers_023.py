#!/usr/bin/env python3
"""Run one fixed .2.3 raw-register capture through its 460800-baud adapter."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON_SOURCE = ROOT / "python"
if str(PYTHON_SOURCE) not in sys.path:
    sys.path.insert(0, str(PYTHON_SOURCE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sdr8266.rxrawreg023 import FIXED_CAPTURE_PREFIX, capture_rawreg_023


def run_capture(port: str, output_prefix: Path, build_receipt_path: Path,
                flash_receipt_path: Path, owned_source_label: str,
                one_shot_freeze_path: Path,
                ci_qualification_path: Path) -> dict[str, Any]:
    if output_prefix.resolve() != FIXED_CAPTURE_PREFIX.resolve():
        raise ValueError(
            f"the RXRAWREG-023 one-shot output prefix is fixed at {FIXED_CAPTURE_PREFIX}"
        )
    return capture_rawreg_023(
        port=port,
        device_alias="Board C/right Wemos D1 mini",
        output_prefix=output_prefix,
        owned_source_label=owned_source_label,
        build_receipt_path=build_receipt_path,
        flash_receipt_path=flash_receipt_path,
        one_shot_freeze_path=one_shot_freeze_path,
        ci_qualification_path=ci_qualification_path,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True,
                        help="freshly mapped Board C ESP8266 CH340 port")
    parser.add_argument("--output-prefix", type=Path, required=True,
                        help="fixed one-shot prefix from the frozen plan")
    parser.add_argument("--build-receipt", type=Path, required=True,
                        help="committed-source-bound isolated .2.3 build receipt")
    parser.add_argument("--flash-receipt", type=Path, required=True,
                        help="Board C exact-image readback receipt for that build")
    parser.add_argument("--one-shot-freeze", type=Path, required=True,
                        help="committed source freeze for the exact one-shot method")
    parser.add_argument("--ci-qualification", type=Path, required=True,
                        help="exact-head three-run hosted qualification receipt")
    parser.add_argument("--owned-source-label", required=True,
                        help="declared source/control label for this capture")
    args = parser.parse_args()
    try:
        receipt = run_capture(args.port, args.output_prefix, args.build_receipt,
                              args.flash_receipt, args.owned_source_label,
                              args.one_shot_freeze, args.ci_qualification)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
