#!/usr/bin/env python3
"""Run one fixed .2.3 raw-register capture through its 460800-baud adapter."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PYTHON_SOURCE = ROOT / "python"
if str(PYTHON_SOURCE) not in sys.path:
    sys.path.insert(0, str(PYTHON_SOURCE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sdr8266.rxrawreg023 import capture_rawreg_023
from sdr8266.rxrawreg023_freeze import verify_execution_prerequisites
from tools.qualify_rxrawreg023_ci import verify_receipt as verify_live_ci_receipt

BUILD_SCHEMA = "sdr8266-iqest-raw-register-build-v1"
FLASH_SCHEMA = "sdr8266-iqest-rawreg-flash-v1"
ENVIRONMENT = "rxrawreg160diag460800"
FIRMWARE_VERSION = "0.2.3-rawreg"
SERIAL_BAUD = 460800


def _load_flash_provenance(port: str, build_receipt_path: Path,
                           flash_receipt_path: Path
                           ) -> tuple[str, dict[str, Any]]:
    build_receipt_path = build_receipt_path.resolve()
    flash_receipt_path = flash_receipt_path.resolve()
    if (not build_receipt_path.is_relative_to(ROOT)
            or not flash_receipt_path.is_relative_to(ROOT)):
        raise ValueError("build and flash receipts must be stored inside this repository")
    build = json.loads(build_receipt_path.read_text(encoding="utf-8"))
    flash = json.loads(flash_receipt_path.read_text(encoding="utf-8"))
    if not isinstance(build, dict) or not isinstance(flash, dict):
        raise ValueError("build and flash receipts must contain JSON objects")
    image = build.get("image")
    if (build.get("schema") != BUILD_SCHEMA or build.get("result") != "PASS"
            or build.get("environment") != ENVIRONMENT
            or build.get("firmware_version") != FIRMWARE_VERSION
            or build.get("cpu_mhz") != 160 or build.get("serial_baud") != SERIAL_BAUD
            or not isinstance(image, dict)):
        raise ValueError("build receipt is not a PASS for the pinned .2.3/460800 image")
    if (flash.get("schema") != FLASH_SCHEMA or flash.get("result") != "PASS"
            or flash.get("port") != port.upper()
            or flash.get("board") != "Board C/right Wemos D1 mini"
            or flash.get("chip") != "ESP8266EX"
            or flash.get("firmware_version") != FIRMWARE_VERSION
            or flash.get("cpu_mhz") != 160 or flash.get("serial_baud") != SERIAL_BAUD
            or flash.get("flash_bytes") != 4 * 1024 * 1024
            or flash.get("preflight_result") != "PASS"
            or flash.get("preflight_radio_off") is not True
            or flash.get("readback_result") != "PASS"
            or flash.get("image_sha256") != flash.get("readback_sha256")
            or flash.get("image_sha256") != image.get("sha256")
            or flash.get("image_bytes") != image.get("bytes")
            or flash.get("build_receipt_sha256") != hashlib.sha256(
                build_receipt_path.read_bytes()).hexdigest().upper()):
        raise ValueError("flash readback receipt does not match the pinned .2.3 image and Board C")
    provenance = dict(flash)
    provenance["flash_receipt_file"] = flash_receipt_path.name
    provenance["flash_receipt_sha256"] = hashlib.sha256(
        flash_receipt_path.read_bytes()).hexdigest().upper()
    provenance["build_receipt_file"] = build_receipt_path.name
    provenance["build_receipt_path"] = build_receipt_path.relative_to(ROOT).as_posix()
    return str(image["sha256"]), provenance


def run_capture(port: str, output_prefix: Path, build_receipt_path: Path,
                flash_receipt_path: Path, owned_source_label: str,
                one_shot_freeze_path: Path,
                ci_qualification_path: Path) -> dict[str, Any]:
    execution = verify_execution_prerequisites(
        one_shot_freeze_path, ci_qualification_path
    )
    verify_live_ci_receipt(ci_qualification_path, head_sha=execution["git_head"])
    if flash_receipt_path.resolve().parent != output_prefix.resolve().parent:
        raise ValueError("flash receipt and capture artifacts must share one evidence directory")
    image_sha256, provenance = _load_flash_provenance(
        port, build_receipt_path, flash_receipt_path
    )
    return capture_rawreg_023(
        port=port,
        device_alias="Board C/right Wemos D1 mini",
        output_prefix=output_prefix,
        expected_image_sha256=image_sha256,
        firmware_readback_provenance=provenance,
        host_execution_provenance=execution,
        owned_source_label=owned_source_label,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True,
                        help="freshly mapped Board C ESP8266 CH340 port")
    parser.add_argument("--output-prefix", type=Path, required=True,
                        help="new prefix for .s26wire and .capture.json")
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
