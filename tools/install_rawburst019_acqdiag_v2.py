#!/usr/bin/env python3
"""Install the matched RAW32 0.1.9 image on Boards A and C."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from install_rawburst019_prepare_go_receivers import _install_image, _source_status
from rawburst019_acqdiag_v2_common import (
    INSTALL_SCHEMA, all_off, read_json, receiver_status, safe_all_off,
    sha256, validate_plan, write_checkpoint,
)


def install(preregistration: Path, output: Path) -> dict[str, Any]:
    preregistration = preregistration.resolve()
    output = output.resolve()
    plan = read_json(preregistration)
    ports, identities = validate_plan(preregistration, plan, live=True)
    if output != (Path(__file__).resolve().parents[1] /
                  plan["outputs"]["installation_checkpoint"]).resolve():
        raise ValueError("installation output path differs from the frozen v2 output map")
    if output.exists():
        raise FileExistsError("refusing to overwrite a v2 installation checkpoint")

    source = plan["source_profile"]
    initial: dict[str, Any] = {}
    for alias, version, baud in (("A", "0.1.3", 115200), ("C", "0.1.5", 460800)):
        initial[alias] = receiver_status(
            alias, ports[alias], identities[alias], version=version, baud=baud)
    initial["B"] = _source_status(
        ports["B"], action="status", identity_sha256=identities["B"])
    if (initial["B"].get("radio_off_verified") is not True or
            initial["B"].get("firmware", {}).get("version") != source["version"]):
        raise RuntimeError("Board B source is not the exact stopped/radio-off profile")

    target = plan["artifacts"]["rawburst019_target"]
    restore = {alias: plan["artifacts"][f"restore_{alias}"] for alias in ("A", "C")}
    receipt: dict[str, Any] = {
        "schema": INSTALL_SCHEMA,
        "mission": plan["mission"],
        "result": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PRE-FLASH-STATUS-PASS",
        "preregistration_file": preregistration.relative_to(
            Path(__file__).resolve().parents[1]).as_posix(),
        "preregistration_sha256": sha256(preregistration),
        "target_image_file": target["image_file"],
        "target_image_sha256": target["image_sha256"],
        "restore_image_sha256_by_alias": {a: restore[a]["image_sha256"] for a in restore},
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "installation_order": ["A", "C"],
        "pre_install_status": initial,
        "steps": [],
        "failure": None,
        "scope": "Only Boards A and C are flashed; image readback is not a full-flash backup or restore.",
    }
    write_checkpoint(output, receipt)
    failure: dict[str, str] | None = None
    try:
        for alias in ("A", "C"):
            receipt["phase"] = f"INSTALLING-{alias}"
            receipt["in_progress_board"] = alias
            write_checkpoint(output, receipt)
            flash = _install_image(ports[alias], target, identities[alias])
            status = receiver_status(
                alias, ports[alias], identities[alias], version="0.1.9", baud=115200)
            if status.get("radio_off_verified") is not True:
                raise RuntimeError(f"Board {alias} 0.1.9 post-install status was not radio-off")
            receipt["steps"].append({
                "sequence": len(receipt["steps"]) + 1,
                "board_alias": alias,
                "port": ports[alias],
                "usb_identity_sha256": identities[alias],
                "flash": flash,
                "post_install_status": status,
                "result": "PASS",
            })
            receipt["in_progress_board"] = None
            receipt["profiles_verified"] = [row["board_alias"] for row in receipt["steps"]]
            write_checkpoint(output, receipt)
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        receipt["failure"] = failure
        receipt["in_progress_board"] = None
        receipt["phase"] = "INSTALL-FAILED"
        try:
            write_checkpoint(output, receipt)
        except (Exception, KeyboardInterrupt) as checkpoint_exc:
            failure["checkpoint_write_failure"] = {
                "type": type(checkpoint_exc).__name__,
                "message": str(checkpoint_exc),
            }

    receipt["phase"] = "FINAL-SAFE-OFF"
    final = safe_all_off(ports, identities)
    receipt["final_safe_off_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off(final)
    receipt["failure"] = failure
    receipt["installed_profiles_verified"] = (
        [row.get("board_alias") for row in receipt["steps"]] == ["A", "C"] and
        all(row.get("result") == "PASS" and
            row.get("post_install_status", {}).get("result") == "PASS" and
            row.get("post_install_status", {}).get("radio_off_verified") is True and
            row.get("post_install_status", {}).get("firmware", {}).get("version") == "0.1.9"
            for row in receipt["steps"]))
    receipt["result"] = (
        "PASS" if failure is None and
        [row["board_alias"] for row in receipt["steps"]] == ["A", "C"] and
        receipt["installed_profiles_verified"] and all_off(final) else "FAIL")
    receipt["phase"] = "COMPLETE"
    write_checkpoint(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = install(args.preregistration, args.output)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": result["result"],
        "installation_checkpoint": str(args.output.resolve()),
        "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
        "installed_boards": [row["board_alias"] for row in result["steps"]],
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
