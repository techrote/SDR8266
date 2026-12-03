#!/usr/bin/env python3
"""Install RAW32 0.1.9 on Board C only, with a durable restore checkpoint."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from install_raw32_matched_receivers import (  # noqa: E402
    _hash, _install_image, _read_json, _source_status, _write_json,
)
from rawburst019_acqdiag_common import (  # noqa: E402
    INSTALL_SCHEMA, _identities, _ports, all_off, receiver_status,
    status_all_off, validate_plan,
)


def _checkpoint(path: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(path, receipt)


def install(preregistration: Path, output: Path) -> dict[str, Any]:
    preregistration = preregistration.resolve()
    output = output.resolve()
    preregistration.relative_to(ROOT.resolve())
    output.relative_to(ROOT.resolve())
    plan = _read_json(preregistration)
    ports, identities = validate_plan(preregistration, plan)
    if output.exists():
        raise FileExistsError("refusing to overwrite an install checkpoint")
    target = plan["artifacts"]["rawburst019_target"]
    restore = plan["artifacts"]["restore_C"]
    receipt: dict[str, Any] = {
        "schema": INSTALL_SCHEMA, "mission": "SDR8266-RX-001", "result": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(), "phase": "PRE-INSTALL",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "target_image_file": target["image_file"],
        "target_image_sha256": target["image_sha256"],
        "restore_image_sha256": restore["image_sha256"],
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "installation_order": ["C"], "in_progress_board": None,
        "pre_install_status": {}, "steps": [], "failure": None,
        "target_flash_attempted": False,
        "scope": "Only Board C is flashed. Image write verification and image-length readback are not a full-flash backup or restore.",
    }
    _checkpoint(output, receipt)
    failures: list[dict[str, str]] = []
    try:
        receipt["phase"] = "PRE-FLASH-STATUS"
        _checkpoint(output, receipt)
        before_a = receiver_status("A", ports["A"], identities["A"], version="0.1.3", baud=115200)
        before_b = _source_status(ports["B"], action="status", identity_sha256=identities["B"])
        before_c = receiver_status("C", ports["C"], identities["C"], version="0.1.5", baud=460800)
        receipt["pre_install_status"] = {"A": before_a, "B": before_b, "C": before_c}
        if any(row.get("radio_off_verified") is not True for row in receipt["pre_install_status"].values()):
            raise RuntimeError("A/B/C were not all verified radio-off immediately before install")

        receipt["phase"] = "INSTALLING"
        receipt["in_progress_board"] = "C"
        receipt["target_flash_attempted"] = True
        _checkpoint(output, receipt)
        flash = _install_image(ports["C"], target, identities["C"])
        post = receiver_status("C", ports["C"], identities["C"], version="0.1.9", baud=115200)
        receipt["steps"].append({
            "sequence": 1, "board_alias": "C", "port": ports["C"],
            "usb_identity_sha256": identities["C"], "flash": flash,
            "post_install_status": post, "result": "PASS",
        })
        receipt["in_progress_board"] = None
        receipt["installed_profiles_verified"] = True
        receipt["phase"] = "SAFE-OFF-VERIFY"
        _checkpoint(output, receipt)
    except (Exception, KeyboardInterrupt) as exc:
        failures.append({"type": type(exc).__name__, "message": str(exc)})
        receipt["failure"] = failures[0]
        receipt["in_progress_board"] = None
        receipt["phase"] = "INSTALL-FAILED"
        _checkpoint(output, receipt)

    target_may_be_present = receipt.get("target_flash_attempted") is True
    final = status_all_off(
        ports, identities,
        receiver_c_version="0.1.9" if target_may_be_present else "0.1.5",
        receiver_c_baud=115200 if target_may_be_present else 460800)
    receipt["final_safe_off_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off(final)
    receipt["failure"] = failures[0] if failures else None
    receipt["result"] = (
        "PASS" if not failures and receipt.get("installed_profiles_verified") and all_off(final)
        else "FAIL"
    )
    receipt["phase"] = "COMPLETE"
    _checkpoint(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = install(args.preregistration, args.output)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": receipt["result"], "phase": receipt["phase"],
        "installation_checkpoint": str(args.output.resolve()),
        "all_devices_radio_off_verified": receipt.get("all_devices_radio_off_verified"),
    }, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
