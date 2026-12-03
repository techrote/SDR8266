#!/usr/bin/env python3
"""Restore exact Board A/C app images after the matched RAW32 v2 screen."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from install_rawburst019_prepare_go_receivers import _install_image
from preregister_rawburst019_acqdiag_v2 import validate_schedule
from rawburst019_acqdiag_v2_common import (
    RESTORE_SCHEMA, RUN_SCHEMA, all_off, read_json, receiver_status,
    safe_all_off, sha256, validate_restore_plan, write_checkpoint,
)

ROOT = Path(__file__).resolve().parents[1]


def restore(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path | None, output: Path) -> dict[str, Any]:
    preregistration, installation_checkpoint, output = (
        preregistration.resolve(), installation_checkpoint.resolve(), output.resolve())
    plan = read_json(preregistration)
    install = read_json(installation_checkpoint)
    ports, identities = validate_restore_plan(preregistration, plan, install)
    if installation_checkpoint != (ROOT / plan["outputs"]["installation_checkpoint"]).resolve():
        raise ValueError("installation checkpoint path differs from the frozen output map")
    if output != (ROOT / plan["outputs"]["restoration_checkpoint"]).resolve():
        raise ValueError("restoration output path differs from the frozen output map")

    run_order = None
    run_hash = None
    if run_order_path is not None:
        run_order_path = run_order_path.resolve()
        if run_order_path != (ROOT / plan["outputs"]["run_order"]).resolve():
            raise ValueError("run-order path differs from the frozen output map")
        run_order = read_json(run_order_path)
        run_hash = sha256(run_order_path)
        if (run_order.get("schema") != RUN_SCHEMA or
                run_order.get("preregistration_sha256") != sha256(preregistration) or
                run_order.get("installation_checkpoint_sha256") != sha256(installation_checkpoint) or
                run_order.get("ports") != ports or
                run_order.get("usb_identity_sha256_by_alias") != identities):
            raise ValueError("run-order receipt does not bind this v2 plan/install/device map")
        validate_schedule(run_order.get("expected_schedule"))

    previous_attempts: list[dict[str, Any]] = []
    if output.exists():
        previous = read_json(output)
        if (previous.get("schema") != RESTORE_SCHEMA or
                previous.get("preregistration_sha256") != sha256(preregistration) or
                previous.get("installation_checkpoint_sha256") != sha256(installation_checkpoint) or
                previous.get("result") not in {"RUNNING", "FAIL"}):
            raise FileExistsError("existing restoration checkpoint is not an incomplete recovery record")
        previous_attempts = previous.get("attempts", [])

    restore_artifacts = {alias: plan["artifacts"][f"restore_{alias}"]
                         for alias in ("A", "C")}
    checkpoint_failures: list[dict[str, str]] = []

    def checkpoint() -> None:
        try:
            write_checkpoint(output, receipt)
        except (Exception, KeyboardInterrupt) as exc:
            checkpoint_failures.append({
                "type": type(exc).__name__, "message": str(exc),
                "phase": receipt.get("phase"),
            })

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
        "restoration_order": ["A", "C"],
        "steps": [],
        "attempts": previous_attempts + [{"started_utc": datetime.now(timezone.utc).isoformat()}],
        "restored_profile_verified_by_alias": {"A": False, "C": False},
        "checkpoint_failures": checkpoint_failures,
        "failure": None,
        "scope": "Exact A/C app-image write/readback and all-board safe-off; not a full-flash restore.",
    }
    checkpoint()

    failures: list[dict[str, str]] = []
    for alias in ("A", "C"):
        artifact = restore_artifacts[alias]
        step: dict[str, Any] = {
            "sequence": len(receipt["steps"]) + 1,
            "board_alias": alias,
            "port": ports[alias],
            "usb_identity_sha256": identities[alias],
            "image_file": artifact["image_file"],
            "image_sha256": artifact["image_sha256"],
            "result": "RUNNING",
        }
        receipt["phase"] = f"RESTORING-{alias}"
        receipt["in_progress_board"] = alias
        receipt["steps"].append(step)
        checkpoint()
        try:
            flash = _install_image(ports[alias], artifact, identities[alias])
            version, baud = (("0.1.3", 115200) if alias == "A" else ("0.1.5", 460800))
            post = receiver_status(
                alias, ports[alias], identities[alias], version=version, baud=baud)
            if post.get("radio_off_verified") is not True:
                raise RuntimeError(f"Board {alias} exact restored profile was not radio-off")
            step.update({"flash": flash, "post_restore_status": post, "result": "PASS"})
            receipt["restored_profile_verified_by_alias"][alias] = True
        except (Exception, KeyboardInterrupt) as exc:
            failure = {"type": type(exc).__name__, "message": str(exc)}
            step.update({"result": "FAIL", "failure": failure})
            failures.append({"board_alias": alias, **failure})
        receipt["in_progress_board"] = None
        checkpoint()

    receipt["phase"] = "FINAL-SAFE-OFF"
    final = safe_all_off(ports, identities)
    receipt["final_safe_off_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off(final)
    receipt["restored_profile_verified"] = (
        receipt["restored_profile_verified_by_alias"] == {"A": True, "C": True})
    receipt["failure"] = failures[0] if failures else None
    receipt["result"] = (
        "PASS" if not failures and receipt["restored_profile_verified"] and
        all_off(final) and not checkpoint_failures else "FAIL")
    receipt["phase"] = "COMPLETE"
    receipt["attempts"][-1].update({
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "result": receipt["result"],
        "all_devices_radio_off_verified": receipt["all_devices_radio_off_verified"],
    })
    failures_before_final_checkpoint = len(checkpoint_failures)
    checkpoint()
    if len(checkpoint_failures) != failures_before_final_checkpoint:
        receipt["result"] = "FAIL"
        receipt["attempts"][-1]["result"] = "FAIL"
        checkpoint()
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
        "restored_profile_verified_by_alias": result["restored_profile_verified_by_alias"],
        "all_devices_radio_off_verified": result.get("all_devices_radio_off_verified"),
        "checkpoint_failures": result.get("checkpoint_failures", []),
        "restoration_checkpoint": str(args.output.resolve()),
    }, indent=2, sort_keys=True))
    return 0 if result["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
