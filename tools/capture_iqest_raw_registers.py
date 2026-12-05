#!/usr/bin/env python3
"""Run the frozen, bounded IQ_EST raw-register conformance capture profile."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rxwire import RX_GAIN_PROFILE_FIXED, capture_rx

_RAWREG_PROFILES = {
    "rxrawreg160": ("0.2.0-rawreg", False),
    "rxrawreg160timing": ("0.2.1-rawreg", True),
    "rxrawreg160accept": ("0.2.2-rawreg", True),
}


def _load_flash_provenance(port: str, build_receipt_path: Path,
                           flash_receipt_path: Path) -> tuple[str, dict[str, object], str]:
    build_receipt_path = build_receipt_path.resolve()
    flash_receipt_path = flash_receipt_path.resolve()
    if not build_receipt_path.is_relative_to(ROOT) or not flash_receipt_path.is_relative_to(ROOT):
        raise ValueError("build and flash receipts must be stored inside this repository")
    build = json.loads(build_receipt_path.read_text(encoding="utf-8"))
    flash = json.loads(flash_receipt_path.read_text(encoding="utf-8"))
    if not isinstance(build, dict) or not isinstance(flash, dict):
        raise ValueError("build and flash receipts must contain JSON objects")
    image = build.get("image")
    profile = _RAWREG_PROFILES.get(str(build.get("environment")))
    if (build.get("schema") != "sdr8266-iqest-raw-register-build-v1"
            or build.get("result") != "PASS"
            or profile is None
            or build.get("cpu_mhz") != 160
            or build.get("firmware_version") != profile[0]
            or not isinstance(image, dict)):
        raise ValueError("build receipt is not a PASS for the pinned 160 MHz candidate")
    if (flash.get("schema") != "sdr8266-iqest-rawreg-flash-v1"
            or flash.get("result") != "PASS"
            or flash.get("port") != port.upper()
            or flash.get("chip") != "ESP8266EX"
            or flash.get("board") != "Board C/right Wemos D1 mini"
            or flash.get("firmware_version") != profile[0]
            or flash.get("cpu_mhz") != 160
            or flash.get("flash_bytes") != 4 * 1024 * 1024
            or flash.get("preflight_result") != "PASS"
            or flash.get("preflight_radio_off") is not True
            or flash.get("readback_result") != "PASS"
            or flash.get("image_sha256") != flash.get("readback_sha256")
            or flash.get("image_sha256") != image.get("sha256")
            or flash.get("image_bytes") != image.get("bytes")
            or flash.get("build_receipt_sha256") != hashlib.sha256(
                build_receipt_path.read_bytes()).hexdigest().upper()):
        raise ValueError("flash readback receipt does not match the pinned build and Board C port")
    provenance = dict(flash)
    provenance["flash_receipt_file"] = flash_receipt_path.name
    provenance["flash_receipt_sha256"] = hashlib.sha256(
        flash_receipt_path.read_bytes()).hexdigest().upper()
    provenance["build_receipt_file"] = build_receipt_path.name
    provenance["build_receipt_path"] = build_receipt_path.relative_to(ROOT).as_posix()
    return str(image["sha256"]), provenance, profile[0]


def run_capture(port: str, output_prefix: Path, build_receipt_path: Path,
                flash_receipt_path: Path, timeout_s: float = 60.0
                ) -> dict[str, object]:
    """Capture the predeclared Board C profile with explicit gain preparation."""
    if (isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s) or timeout_s <= 0 or timeout_s > 60):
        raise ValueError("capture transfer timeout must be greater than zero and at most 60 seconds")
    if flash_receipt_path.resolve().parent != output_prefix.resolve().parent:
        raise ValueError("flash receipt and capture artifacts must share one evidence directory")
    expected_image_sha256, flash_provenance, expected_firmware_version = _load_flash_provenance(
        port, build_receipt_path, flash_receipt_path
    )
    return capture_rx(
        port=port,
        device_alias="Board C/right Wemos D1 mini",
        channel=1,
        sample_count=64,
        window_k=11,
        gain_profile=RX_GAIN_PROFILE_FIXED,
        decimation=16,
        pll_offset_units=0,
        owned_source_label=(
            "no controlled TX source; ambient RF unclassified; "
            "IQ_EST application-transform conformance only"
        ),
        output_prefix=output_prefix,
        timeout_s=float(timeout_s),
        prepare_receiver=True,
        capture_raw_registers=True,
        expected_firmware_version=expected_firmware_version,
        expected_cpu_mhz=160,
        expected_flash_bytes=4 * 1024 * 1024,
        expected_firmware_sha256=expected_image_sha256,
        firmware_readback_provenance=flash_provenance,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True,
                        help="freshly mapped Board C ESP8266 CH340 port")
    parser.add_argument("--output-prefix", type=Path, required=True,
                        help="new output prefix; existing capture files are preserved")
    parser.add_argument("--build-receipt", type=Path, required=True,
                        help="clean source-bound 160 MHz raw-register build receipt")
    parser.add_argument("--flash-receipt", type=Path, required=True,
                        help="Board C exact-image readback receipt for the same build")
    parser.add_argument("--timeout-s", type=float, default=60.0,
                        help="finite payload-transfer timeout in seconds (default: 60)")
    args = parser.parse_args()
    try:
        receipt = run_capture(args.port, args.output_prefix,
                              args.build_receipt, args.flash_receipt, args.timeout_s)
    except Exception as exc:
        attempt_file = getattr(exc, "failure_receipt_file", None)
        parser.error(f"{exc}" + (f"; durable attempt receipt: {attempt_file}"
                                  if attempt_file else ""))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt.get("result") == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
