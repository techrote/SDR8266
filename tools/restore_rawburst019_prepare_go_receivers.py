#!/usr/bin/env python3
"""Idempotently restore the exact A/C app images from a 0.1.9 checkpoint."""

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
    _hash, _install_image, _read_json, _repo_file, _source_status, _write_json,
)
from install_rawburst019_prepare_go_receivers import (  # noqa: E402
    INSTALL_SCHEMA, _identities, _ports, _receiver_status, _repo_path,
    _safe_final, _validate_plan,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402

RESTORE_SCHEMA = "sdr8266-rawburst019-ready-go-restoration/1"


def _checkpoint(path: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(path, receipt)


def _validate_install(plan_path: Path, plan: dict[str, Any],
                      install_path: Path, install: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    ports, identities = _ports(plan), _identities(plan)
    if (install.get("schema") != INSTALL_SCHEMA or
            install.get("result") not in {"RUNNING", "FAIL", "PASS"} or
            install.get("preregistration_sha256") != _hash(plan_path) or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("target_image_sha256") !=
            plan["artifacts"]["rawburst019_target"]["image_sha256"] or
            install.get("restore_image_sha256_by_alias") != {
                alias: plan["artifacts"][f"restore_{alias}"]["image_sha256"]
                for alias in ("A", "C")}):
        raise ValueError("install checkpoint does not bind this plan, target and exact restore images")
    if not install_path.is_file():
        raise FileNotFoundError("installation checkpoint is missing")
    return ports, identities


def restore(preregistration: Path, installation_checkpoint: Path,
            run_order_path: Path | None, output: Path) -> dict[str, Any]:
    preregistration = _repo_path(preregistration, "preregistration")
    installation_checkpoint = _repo_path(installation_checkpoint, "installation checkpoint")
    if run_order_path is not None:
        run_order_path = _repo_path(run_order_path, "run-order receipt")
    output = _repo_path(output, "restoration checkpoint")
    plan = _read_json(preregistration)
    install = _read_json(installation_checkpoint)
    _validate_plan(preregistration, plan, live=False)
    ports, identities = _validate_install(
        preregistration, plan, installation_checkpoint, install)
    if run_order_path is not None:
        run_order = _read_json(run_order_path)
        if (run_order.get("schema") != "sdr8266-rawburst019-ready-go-run-order/1" or
                run_order.get("preregistration_sha256") != _hash(preregistration) or
                run_order.get("installation_checkpoint_sha256") != _hash(installation_checkpoint) or
                run_order.get("ports") != ports or
                run_order.get("usb_identity_sha256_by_alias") != identities):
            raise ValueError("run-order receipt does not bind this install and identity map")
    else:
        run_order = None

    if output.exists():
        previous = _read_json(output)
        if (previous.get("schema") != RESTORE_SCHEMA or
                previous.get("preregistration_sha256") != _hash(preregistration) or
                previous.get("installation_checkpoint_sha256") != _hash(installation_checkpoint) or
                previous.get("result") not in {"RUNNING", "FAIL"}):
            raise FileExistsError("existing restoration receipt is not a resumable RUNNING/FAIL checkpoint for this exact transaction")
    else:
        previous = {}

    receipt: dict[str, Any] = {
        "schema": RESTORE_SCHEMA, "mission": "SDR8266-RX-001", "result": "RUNNING",
        "created_utc": previous.get("created_utc", datetime.now(timezone.utc).isoformat()),
        "phase": "PRE-RESTORE-COMPLETE",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration),
        "installation_checkpoint_file": installation_checkpoint.relative_to(ROOT).as_posix(),
        "installation_checkpoint_sha256": _hash(installation_checkpoint),
        "run_order_file": run_order_path.relative_to(ROOT).as_posix() if run_order_path else None,
        "run_order_sha256": _hash(run_order_path) if run_order_path else None,
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "restoration_order": ["A", "C"], "in_progress_board": None,
        "steps": [], "failure": [],
        "scope": "Exact app-image write verification and image-length readback; not a full-flash dump or full-flash restoration.",
    }
    _checkpoint(output, receipt)
    failures: list[dict[str, Any]] = []
    for alias in ("A", "C"):
        receipt["phase"] = "RESTORING"
        receipt["in_progress_board"] = alias
        _checkpoint(output, receipt)
        try:
            validate_candidate_fingerprint(ports[alias], identities[alias])
            artifact = plan["artifacts"][f"restore_{alias}"]
            flash = _install_image(ports[alias], artifact, identities[alias])
            profile = plan["receiver_profiles_before_install"][alias]
            status = _receiver_status(
                alias, ports[alias], identities[alias],
                version=profile["version"], baud=profile["baud"])
            step = {"board_alias": alias, "port": ports[alias],
                    "usb_identity_sha256": identities[alias],
                    "image_file": artifact["image_file"],
                    "image_sha256": artifact["image_sha256"],
                    "flash": flash, "post_restore_status": status,
                    "result": "PASS"}
        except (Exception, KeyboardInterrupt) as exc:
            failure = {"board_alias": alias, "type": type(exc).__name__, "message": str(exc)}
            failures.append(failure)
            step = {**failure, "port": ports[alias],
                    "usb_identity_sha256": identities[alias], "result": "FAIL"}
        receipt["steps"].append({"sequence": len(receipt["steps"]) + 1, **step})
        receipt["failure"] = list(failures)
        receipt["in_progress_board"] = None
        receipt["phase"] = "BOARD-RESTORE-COMPLETE" if step["result"] == "PASS" else "BOARD-RESTORE-FAILED"
        _checkpoint(output, receipt)

    receipt["phase"] = "SAFE-OFF-VERIFY"
    _checkpoint(output, receipt)
    final = _safe_final(ports, identities)
    restored_profiles = True
    for alias in ("A", "C"):
        expected = plan["receiver_profiles_before_install"][alias]
        state = final.get(alias, {})
        info = state.get("firmware", {})
        restored_profiles &= (
            state.get("radio_off_verified") is True and
            info.get("version") == expected["version"] and
            info.get("cpu_mhz") == expected["cpu_mhz"] and
            state.get("host_baud") == expected["baud"])
    all_off = all(final.get(alias, {}).get("radio_off_verified") is True for alias in "ABC")
    run_complete = (
        run_order is not None and run_order.get("result") == "PASS" and
        run_order.get("completed_sequence_count") == 16 and
        run_order.get("all_devices_radio_off_verified") is True)
    gates = not failures and restored_profiles and all_off
    receipt["final_safe_off_status"] = final
    receipt["restored_profiles_verified"] = bool(restored_profiles)
    receipt["all_devices_radio_off_verified"] = all_off
    receipt["restoration_mode"] = "full-run" if run_complete else "recovery-without-complete-run-order"
    receipt["result"] = ("PASS" if gates and run_complete else
                         "RESTORED-UNVERIFIED" if gates else "FAIL")
    receipt["phase"] = "COMPLETE" if receipt["result"] != "FAIL" else "FAILED-SAFE-OFF-ATTEMPTED"
    receipt["failure"] = failures or None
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
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] in {"PASS", "RESTORED-UNVERIFIED"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
