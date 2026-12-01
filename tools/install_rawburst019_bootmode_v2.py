#!/usr/bin/env python3
"""Install RAW32 0.1.9 on Board C for the preregistered session crossover."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from install_rawburst019_prepare_go_receivers import _install_image
from rawburst019_bootmode_common_v2 import (
    INSTALL_SCHEMA,
    all_off,
    read_json,
    safe_all_off,
    sha256,
    validate_plan,
    write_checkpoint,
)
from preregister_rawburst019_bootmode import validate_preflight_freshness
from install_rawburst019_prepare_go_receivers import identify_rawburst_port
from sdr8266.serialbench import _connect, validate_candidate_fingerprint
from sdr8266.txcontrol import _public_info, _read_tx_info, _safe_shutdown

ROOT = Path(__file__).resolve().parents[1]


def _initial_receiver_status(alias: str, port: str, identity: str, *,
                              version: str, baud: int) -> dict[str, Any]:
    """Read the known receiver profile without requiring its radio to be off."""
    validate_candidate_fingerprint(port, identity)
    info = identify_rawburst_port(port, baud=baud)
    known = (
        info.get("firmware") == "sdr8266-rawburst" and
        info.get("version") == version and
        info.get("chip") == "ESP8266EX" and
        info.get("flash_bytes") == 4_194_304 and
        info.get("cpu_mhz") == (160 if version == "0.1.5" else 80) and
        info.get("channel") == 0 and
        info.get("rx_pll_offset_units") == 0 and
        info.get("map_safe") is True
    )
    radio_off = known and info.get("radio") == "off"
    return {
        "result": "PASS" if radio_off else "FAIL",
        "device_alias": f"Board {alias}",
        "port": port,
        "host_baud": baud,
        "usb_identity_sha256": identity,
        "firmware": info,
        "known_supported_profile": known,
        "radio_off_verified": radio_off,
    }


def _initial_source_status(port: str, identity: str) -> dict[str, Any]:
    """Read Board B INFO directly so a supported active profile can be stopped safely."""
    validate_candidate_fingerprint(port, identity)
    with _connect(port, 115200, timeout=0.25) as serial_port:
        info = _read_tx_info(serial_port)
    firmware = _public_info(info)
    capabilities = set(str(firmware.get("capabilities", "")).split(","))
    known = (
        firmware.get("firmware") == "sdr8266-tx-fixed-2412" and
        firmware.get("version") == "0.1.18" and
        firmware.get("chip") == "ESP8266EX" and
        firmware.get("flash_bytes") == 4_194_304 and
        "rawburst-window" in capabilities
    )
    radio_off = known and _safe_shutdown(info)
    return {
        "result": "PASS" if radio_off else "FAIL",
        "device_alias": "Board B",
        "port": port,
        "host_baud": 115200,
        "usb_identity_sha256": identity,
        "firmware": firmware,
        "known_supported_profile": known,
        "radio_off_verified": radio_off,
        "shutdown_checks_passed": radio_off,
    }


def _record_active_state_recovery(preregistration: Path, output: Path,
                                  plan: dict[str, Any], ports: dict[str, str],
                                  identities: dict[str, str], initial: dict[str, Any],
                                  active_aliases: list[str]) -> dict[str, Any]:
    failure = {
        "type": "RuntimeError",
        "message": (
            f"supported Board(s) {','.join(active_aliases)} reported active before install; "
            "identity-bound safe-off was attempted and installation was aborted before flash"),
    }
    recovery: dict[str, Any] = {
        "schema": INSTALL_SCHEMA,
        "mission": plan["mission"],
        "result": "FAIL",
        "phase": "PRE-FLASH-ACTIVE-STATE-SAFE-OFF",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": sha256(preregistration),
        "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "installation_order": ["C"],
        "pre_install_status": initial,
        "steps": [],
        "failure": failure,
    }
    try:
        recovery["pre_install_safe_off_status"] = safe_all_off(ports, identities)
    except (Exception, KeyboardInterrupt) as exc:
        recovery["pre_install_safe_off_status"] = {}
        recovery["pre_install_safe_off_failure"] = {
            "type": type(exc).__name__, "message": str(exc),
        }
    recovery["all_devices_radio_off_verified"] = all_off(
        recovery["pre_install_safe_off_status"])
    recovery["pre_install_safe_off_result"] = (
        "PASS" if recovery["all_devices_radio_off_verified"] else "FAIL")
    recovery["failure"]["message"] += (
        f"; safe-off verification={recovery['pre_install_safe_off_result']}")
    write_checkpoint(output, recovery)
    return recovery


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
        "A": _initial_receiver_status("A", ports["A"], identities["A"],
                                       version="0.1.3", baud=115200),
        "B": _initial_source_status(ports["B"], identities["B"]),
        "C": _initial_receiver_status("C", ports["C"], identities["C"],
                                       version="0.1.5", baud=460800),
    }
    active_known = [alias for alias, row in initial.items()
                    if row.get("known_supported_profile") is True and
                    row.get("radio_off_verified") is not True]
    if active_known:
        recovery = _record_active_state_recovery(
            preregistration, output, plan, ports, identities, initial, active_known)
        raise RuntimeError(recovery["failure"]["message"])
    if (not all(row.get("known_supported_profile") is True
                for row in initial.values()) or
            not all(row.get("radio_off_verified") is True
                    for row in initial.values())):
        raise RuntimeError(
            "A/B/C pre-install status did not prove the known supported off profiles; "
            "no recovery command was issued")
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
                from restore_rawburst019_bootmode_v2 import restore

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
        from restore_rawburst019_bootmode_v2 import restore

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
