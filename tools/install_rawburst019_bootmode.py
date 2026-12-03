#!/usr/bin/env python3
"""Install RAW32 0.1.9 on Board C for the preregistered session crossover."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from install_rawburst019_prepare_go_receivers import _install_image
from rawburst019_bootmode_common import (
    INSTALL_SCHEMA,
    all_off,
    read_json,
    receiver_status,
    safe_all_off,
    sha256,
    source_status,
    validate_plan,
    write_checkpoint,
)
from preregister_rawburst019_bootmode import validate_preflight_freshness

ROOT = Path(__file__).resolve().parents[1]


def install(preregistration: Path, output: Path) -> dict[str, Any]:
    preregistration, output = preregistration.resolve(), output.resolve()
    plan, ports, identities = validate_plan(preregistration, live=True)
    validate_preflight_freshness(plan)
    expected_output = (ROOT / plan["outputs"]["installation_checkpoint"]).resolve()
    if output != expected_output:
        raise ValueError("installation checkpoint path differs from the frozen plan")
    if output.exists():
        raise FileExistsError("refusing to overwrite the installation checkpoint")

    target = plan["artifacts"]["rawburst019_target"]
    restore = plan["artifacts"]["restore_C"]
    initial = {
        "A": receiver_status("A", ports["A"], identities["A"],
                             version="0.1.3", baud=115200),
        "B": source_status(ports["B"], identities["B"], action="status"),
        "C": receiver_status("C", ports["C"], identities["C"],
                             version="0.1.5", baud=460800),
    }
    if not all(row.get("radio_off_verified") is True for row in initial.values()):
        raise RuntimeError("all A/B/C boards must be positively identified radio-off before install")
    if (initial["A"].get("firmware", {}).get("version") != "0.1.3" or
            initial["C"].get("firmware", {}).get("version") != "0.1.5" or
            initial["B"].get("firmware", {}).get("version") != "0.1.18"):
        raise RuntimeError("pre-install device profiles differ from the frozen restoration/source profiles")

    receipt: dict[str, Any] = {
        "schema": INSTALL_SCHEMA,
        "mission": plan["mission"],
        "result": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PRE-FLASH-STATUS-PASS",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": sha256(preregistration),
        "target_image_file": target["image_file"],
        "target_image_sha256": target["image_sha256"],
        "restore_image_sha256_by_alias": {"C": restore["image_sha256"]},
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "installation_order": ["C"],
        "pre_install_status": initial,
        "steps": [],
        "failure": None,
        "scope": "Only Board C is flashed; Board A and source Board B are not written.",
    }
    write_checkpoint(output, receipt)
    failure: dict[str, str] | None = None
    try:
        receipt["phase"] = "INSTALLING-C"
        receipt["in_progress_board"] = "C"
        write_checkpoint(output, receipt)
        flash = _install_image(ports["C"], target, identities["C"])
        post = receiver_status("C", ports["C"], identities["C"],
                              version="0.1.9", baud=115200)
        if post.get("radio_off_verified") is not True:
            raise RuntimeError("Board C 0.1.9 post-install state was not radio-off")
        receipt["steps"].append({
            "sequence": 1,
            "board_alias": "C",
            "port": ports["C"],
            "usb_identity_sha256": identities["C"],
            "flash": flash,
            "post_install_status": post,
            "result": "PASS",
        })
        receipt["in_progress_board"] = None
        receipt["profiles_verified"] = ["C"]
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        receipt["failure"] = failure
        receipt["in_progress_board"] = None
        receipt["phase"] = "INSTALL-FAILED"
    finally:
        receipt["phase"] = "FINAL-SAFE-OFF"
        try:
            receipt["final_safe_off_status"] = safe_all_off(ports, identities)
        except (Exception, KeyboardInterrupt) as exc:
            receipt["final_safe_off_status"] = {}
            receipt["final_safe_off_failure"] = {
                "type": type(exc).__name__, "message": str(exc),
            }
            if failure is None:
                failure = {"type": type(exc).__name__, "message": str(exc)}
        receipt["all_devices_radio_off_verified"] = all_off(
            receipt["final_safe_off_status"])
        receipt["installed_profiles_verified"] = (
            [row.get("board_alias") for row in receipt["steps"]] == ["C"] and
            receipt["steps"][0].get("post_install_status", {}).get("firmware", {}).get(
                "version") == "0.1.9")
        receipt["failure"] = failure
        receipt["result"] = (
            "PASS" if failure is None and receipt["installed_profiles_verified"] and
            receipt["all_devices_radio_off_verified"] else "FAIL")
        receipt["phase"] = "COMPLETE"
        try:
            write_checkpoint(output, receipt)
        except (Exception, KeyboardInterrupt) as checkpoint_exc:
            checkpoint_failure = {
                "type": type(checkpoint_exc).__name__,
                "message": f"terminal installation checkpoint failed: {checkpoint_exc}",
            }
            if failure is None:
                failure = checkpoint_failure
            else:
                receipt["checkpoint_failure"] = checkpoint_failure
            receipt["failure"] = failure
            receipt["result"] = "FAIL"
            receipt["phase"] = "COMPLETE-CHECKPOINT-FAILURE"
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = install(args.preregistration, args.output)
    except (OSError, ValueError, KeyError, RuntimeError, KeyboardInterrupt) as exc:
        recovery = None
        preregistration = args.preregistration.resolve()
        installation_checkpoint = args.output.resolve()
        try:
            checkpoint = read_json(installation_checkpoint)
            if checkpoint.get("phase") in {
                    "INSTALLING-C", "INSTALL-FAILED", "FINAL-SAFE-OFF", "COMPLETE"}:
                plan = read_json(preregistration)
                from restore_rawburst019_bootmode import restore

                recovery_path = (ROOT / plan["outputs"]["restoration_checkpoint"]).resolve()
                recovery = restore(
                    preregistration, installation_checkpoint, None, recovery_path,
                    recovery_failure={"type": type(exc).__name__, "message": str(exc)})
        except (OSError, ValueError, KeyError, RuntimeError, KeyboardInterrupt) as recovery_exc:
            recovery = {"result": "FAIL",
                        "failure": f"{type(recovery_exc).__name__}: {recovery_exc}"}
        print(json.dumps({
            "result": "FAIL",
            "failure": {"type": type(exc).__name__, "message": str(exc)},
            "automatic_restoration_result": recovery.get("result") if recovery else None,
        }, indent=2, sort_keys=True))
        return 1
    recovery = None
    if result["result"] != "PASS":
        plan = read_json(args.preregistration)
        from restore_rawburst019_bootmode import restore

        recovery_path = (ROOT / plan["outputs"]["restoration_checkpoint"]).resolve()
        try:
            recovery = restore(
                args.preregistration, args.output, None, recovery_path,
                recovery_failure=result.get("failure"))
        except (OSError, ValueError, KeyError, RuntimeError, KeyboardInterrupt) as exc:
            recovery = {"result": "FAIL", "failure": f"{type(exc).__name__}: {exc}"}
    print(json.dumps({
        "result": result["result"],
        "installation_checkpoint": str(args.output.resolve()),
        "installed_boards": [row["board_alias"] for row in result["steps"]],
        "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
        "automatic_restoration_result": recovery.get("result") if recovery else None,
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
