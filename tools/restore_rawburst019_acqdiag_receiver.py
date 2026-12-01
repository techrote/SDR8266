#!/usr/bin/env python3
"""Restore Board C after the RAW32 0.1.9 acquisition diagnostic."""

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
    _hash, _install_image, _read_json, _write_json,
)
from install_rawburst019_prepare_go_receivers import _safe_final  # noqa: E402
from rawburst019_acqdiag_common import (  # noqa: E402
    INSTALL_SCHEMA, RESTORE_SCHEMA, RUN_SCHEMA,
    all_off, receiver_status, validate_restore_plan,
)


def _checkpoint(path: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(path, receipt)


def restore(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path | None, output: Path) -> dict[str, Any]:
    preregistration = preregistration.resolve()
    installation_checkpoint = installation_checkpoint.resolve()
    output = output.resolve()
    for path, label in ((preregistration, "preregistration"),
                        (installation_checkpoint, "installation checkpoint"),
                        (output, "restoration checkpoint")):
        path.relative_to(ROOT.resolve())
    if run_order_path is not None:
        run_order_path = run_order_path.resolve()
        run_order_path.relative_to(ROOT.resolve())
    plan = _read_json(preregistration)
    # Recovery validates only the frozen plan hash, board identity baseline,
    # and exact restore image; it stays usable after experiment-source fixes.
    ports, identities = validate_restore_plan(preregistration, plan)
    install = _read_json(installation_checkpoint)
    if (install.get("schema") != INSTALL_SCHEMA or
            install.get("result") not in {"RUNNING", "FAIL", "PASS"} or
            install.get("preregistration_sha256") != _hash(preregistration) or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("target_image_sha256") != plan["artifacts"]["rawburst019_target"]["image_sha256"] or
            install.get("restore_image_sha256") != plan["artifacts"]["restore_C"]["image_sha256"]):
        raise ValueError("install checkpoint does not bind this plan and exact C restoration image")
    run_order = None
    if run_order_path is not None:
        run_order = _read_json(run_order_path)
        if (run_order.get("schema") != RUN_SCHEMA or
                run_order.get("preregistration_sha256") != _hash(preregistration) or
                run_order.get("installation_checkpoint_sha256") != _hash(installation_checkpoint) or
                run_order.get("ports") != ports or
                run_order.get("usb_identity_sha256_by_alias") != identities):
            raise ValueError("run-order receipt does not bind this plan/install/device identity")

    if output.exists():
        previous = _read_json(output)
        if (previous.get("schema") != RESTORE_SCHEMA or
                previous.get("preregistration_sha256") != _hash(preregistration) or
                previous.get("installation_checkpoint_sha256") != _hash(installation_checkpoint) or
                previous.get("result") not in {"RUNNING", "FAIL"}):
            raise FileExistsError("existing restoration receipt is not a resumable checkpoint")
    else:
        previous = {}
    restore_artifact = plan["artifacts"]["restore_C"]
    receipt: dict[str, Any] = {
        "schema": RESTORE_SCHEMA, "mission": "SDR8266-RX-001", "result": "RUNNING",
        "created_utc": previous.get("created_utc", datetime.now(timezone.utc).isoformat()),
        "phase": "PRE-RESTORE", "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": _hash(installation_checkpoint),
        "run_order_file": run_order_path.relative_to(ROOT).as_posix() if run_order_path else None,
        "run_order_sha256": _hash(run_order_path) if run_order_path else None,
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "restoration_order": ["C"], "in_progress_board": "C", "steps": [],
        "failure": None,
        "scope": "Exact Board C app-image restoration and image-length readback; not a full-flash dump or restore.",
    }
    _checkpoint(output, receipt)
    failures: list[dict[str, str]] = []
    try:
        receipt["phase"] = "RESTORING-C"
        _checkpoint(output, receipt)
        flash = _install_image(ports["C"], restore_artifact, identities["C"])
        post = receiver_status("C", ports["C"], identities["C"], version="0.1.5", baud=460800)
        receipt["steps"].append({
            "sequence": 1, "board_alias": "C", "port": ports["C"],
            "usb_identity_sha256": identities["C"], "image_file": restore_artifact["image_file"],
            "image_sha256": restore_artifact["image_sha256"], "flash": flash,
            "post_restore_status": post, "result": "PASS",
        })
    except (Exception, KeyboardInterrupt) as exc:
        failures.append({"type": type(exc).__name__, "message": str(exc)})
    receipt["failure"] = failures[0] if failures else None
    receipt["in_progress_board"] = None
    receipt["phase"] = "SAFE-OFF-VERIFY"
    _checkpoint(output, receipt)

    # A failed or interrupted app write can leave C on either known profile.
    # Probe the two admitted baud/version combinations and issue OFF through
    # the matching firmware path before claiming source-off.
    final = _safe_final(ports, identities)
    receipt["final_safe_off_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off(final)
    restored_profile = (
        not failures and bool(receipt["steps"]) and
        receipt["steps"][0].get("post_restore_status", {}).get("result") == "PASS"
    )
    run_complete = (
        run_order is not None and run_order.get("result") == "PASS" and
        run_order.get("completed_sequence_count") == 8 and
        run_order.get("all_devices_radio_off_verified") is True
    )
    receipt["restored_profile_verified"] = restored_profile
    receipt["failure"] = failures[0] if failures else None
    receipt["result"] = (
        "PASS" if restored_profile and all_off(final) and run_complete
        else "RESTORED-UNVERIFIED" if restored_profile and all_off(final)
        else "FAIL"
    )
    receipt["phase"] = "COMPLETE"
    _checkpoint(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-checkpoint", type=Path, required=True)
    parser.add_argument("--run-order", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = restore(args.preregistration, args.installation_checkpoint,
                          args.run_order, args.output)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": receipt["result"], "phase": receipt["phase"],
        "restored_profile_verified": receipt.get("restored_profile_verified"),
        "all_devices_radio_off_verified": receipt.get("all_devices_radio_off_verified"),
        "restoration_checkpoint": str(args.output.resolve()),
    }, indent=2, sort_keys=True))
    return 0 if receipt["result"] in {"PASS", "RESTORED-UNVERIFIED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
