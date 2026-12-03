#!/usr/bin/env python3
"""Restore Board C's exact pre-experiment app image and verify all boards off."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from install_rawburst019_prepare_go_receivers import _install_image
from rawburst019_bootmode_common_v2 import (
    RESTORE_SCHEMA,
    RUN_SCHEMA,
    all_off,
    read_json,
    receiver_status,
    safe_all_off,
    sha256,
    validate_plan,
    write_checkpoint,
)

ROOT = Path(__file__).resolve().parents[1]


def restore(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path | None, output: Path, *,
            recovery_failure: dict[str, str] | None = None) -> dict[str, Any]:
    preregistration, installation_checkpoint, output = (
        preregistration.resolve(), installation_checkpoint.resolve(), output.resolve())
    plan, ports, identities = validate_plan(preregistration, live=True)
    install_path = (ROOT / plan["outputs"]["installation_checkpoint"]).resolve()
    output_path = (ROOT / plan["outputs"]["restoration_checkpoint"]).resolve()
    if installation_checkpoint != install_path or output != output_path:
        raise ValueError("installation or restoration path differs from the frozen plan")
    install = read_json(installation_checkpoint)
    if (install.get("schema") != "sdr8266-rawburst019-bootmode-installation/1" or
            install.get("preregistration_sha256") != sha256(preregistration) or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities):
        raise ValueError("installation receipt does not bind this plan/device map")

    run_order: dict[str, Any] | None = None
    run_hash: str | None = None
    if run_order_path is not None:
        run_order_path = run_order_path.resolve()
        expected_run = (ROOT / plan["outputs"]["run_order"]).resolve()
        if run_order_path != expected_run:
            raise ValueError("run-order path differs from the frozen plan")
        run_order = read_json(run_order_path)
        run_hash = sha256(run_order_path)
        if (run_order.get("schema") != RUN_SCHEMA or
                run_order.get("preregistration_sha256") != sha256(preregistration) or
                run_order.get("installation_checkpoint_sha256") != sha256(installation_checkpoint)):
            raise ValueError("run order does not bind the frozen plan and installation checkpoint")

    attempts: list[dict[str, Any]] = []
    if output.exists():
        previous = read_json(output)
        if (previous.get("schema") != RESTORE_SCHEMA or
                previous.get("preregistration_sha256") != sha256(preregistration) or
                previous.get("installation_checkpoint_sha256") != sha256(installation_checkpoint) or
                previous.get("result") not in {"RUNNING", "FAIL"}):
            raise FileExistsError("existing restoration receipt is not a retryable incomplete recovery")
        attempts = previous.get("attempts", [])

    artifact = plan["artifacts"]["restore_C"]
    receipt: dict[str, Any] = {
        "schema": RESTORE_SCHEMA,
        "mission": plan["mission"],
        "result": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PRE-RESTORE",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": sha256(preregistration),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": sha256(installation_checkpoint),
        "run_order_file": run_order_path.relative_to(ROOT).as_posix() if run_order_path else None,
        "run_order_sha256": run_hash,
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "restoration_order": ["C"],
        "attempts": attempts + [{"started_utc": datetime.now(timezone.utc).isoformat()}],
        "restored_profile_verified_by_alias": {"C": False},
        "failure": None,
        "recovery_triggering_failure": recovery_failure,
        "scope": "Exact Board C application-image restore and final A/B/C safe-off; not a full-flash restore.",
    }
    failure: dict[str, str] | None = None
    checkpoint_failures: list[dict[str, str]] = []

    def checkpoint() -> bool:
        try:
            write_checkpoint(output, receipt)
            return True
        except (Exception, KeyboardInterrupt) as exc:
            checkpoint_failures.append({
                "type": type(exc).__name__, "message": str(exc),
            })
            return False

    checkpoint()
    try:
        receipt["phase"] = "PRE-RESTORE-SAFE-OFF"
        try:
            receipt["pre_restore_safe_off"] = safe_all_off(ports, identities)
        except (Exception, KeyboardInterrupt) as exc:
            receipt["pre_restore_safe_off"] = {}
            receipt["pre_restore_safe_off_failure"] = {
                "type": type(exc).__name__, "message": str(exc),
            }
        receipt["pre_restore_safe_off_result"] = (
            "PASS" if all_off(receipt["pre_restore_safe_off"]) else "FAIL")
        # Restoration proceeds after the bounded stop attempt even when a
        # status query fails. The exact write/readback and final off checks
        # determine whether recovery actually succeeded.
        receipt["phase"] = "RESTORING-C"
        receipt["in_progress_board"] = "C"
        checkpoint()
        flash = _install_image(ports["C"], artifact, identities["C"])
        post = receiver_status("C", ports["C"], identities["C"],
                              version="0.1.5", baud=460800)
        if post.get("radio_off_verified") is not True:
            raise RuntimeError("restored Board C profile is not radio-off")
        receipt["restoration_step"] = {
            "board_alias": "C",
            "port": ports["C"],
            "usb_identity_sha256": identities["C"],
            "image_file": artifact["image_file"],
            "image_sha256": artifact["image_sha256"],
            "flash": flash,
            "post_restore_status": post,
            "result": "PASS",
        }
        receipt["restored_profile_verified_by_alias"]["C"] = True
        receipt["in_progress_board"] = None
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        receipt["failure"] = failure
        receipt["in_progress_board"] = None
    finally:
        receipt["phase"] = "FINAL-SAFE-OFF"
        try:
            receipt["final_safe_off_status"] = safe_all_off(ports, identities)
        except (Exception, KeyboardInterrupt) as exc:
            receipt["final_safe_off_status"] = {}
            receipt["final_safe_off_failure"] = {
                "type": type(exc).__name__, "message": str(exc),
            }
        receipt["all_devices_radio_off_verified"] = all_off(
            receipt["final_safe_off_status"])
        receipt["restored_profile_verified"] = all(
            receipt["restored_profile_verified_by_alias"].values())
        receipt["failure"] = failure
        receipt["result"] = (
            "PASS" if failure is None and receipt["restored_profile_verified"] and
            receipt["all_devices_radio_off_verified"] and not checkpoint_failures else "FAIL")
        receipt["phase"] = "COMPLETE"
        if checkpoint_failures:
            receipt["checkpoint_failures"] = checkpoint_failures
        receipt["attempts"][-1].update({
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "result": receipt["result"],
            "all_devices_radio_off_verified": receipt["all_devices_radio_off_verified"],
        })
        if not checkpoint():
            receipt["result"] = "FAIL"
            receipt["attempts"][-1]["result"] = "FAIL"
            receipt["checkpoint_failures"] = checkpoint_failures
            try:
                write_checkpoint(output, receipt)
            except (Exception, KeyboardInterrupt) as exc:
                checkpoint_failures.append({
                    "type": type(exc).__name__, "message": str(exc),
                })
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = restore(args.preregistration, args.installation_checkpoint,
                         args.run_order, args.output)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": result["result"],
        "restored_profile_verified": result["restored_profile_verified"],
        "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
        "restoration_checkpoint": str(args.output.resolve()),
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
