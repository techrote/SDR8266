#!/usr/bin/env python3
"""Independently verify 0.1.8 screen restoration hashes and safe-off readbacks."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _repo_path(relative: str) -> Path:
    value = (ROOT / relative).resolve()
    if not value.is_relative_to(ROOT.resolve()):
        raise ValueError(f"receipt path escapes the repository: {relative}")
    return value


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object at {path}")
    return value


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def verify(preregistration_path: Path, installation_path: Path,
           run_order_path: Path, restoration_path: Path) -> dict[str, Any]:
    try:
        run_order_path.resolve().relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError("run-order evidence must be inside the repository") from exc
    plan = _read(preregistration_path)
    install = _read(installation_path)
    restoration = _read(restoration_path)
    plan_hash = _hash(preregistration_path)
    install_hash = _hash(installation_path)
    identities = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    ports = {
        "A": plan.get("receivers", {}).get("A", {}).get("port_at_preflight"),
        "B": plan.get("source_profile", {}).get("port_at_preflight"),
        "C": plan.get("receivers", {}).get("C", {}).get("port_at_preflight"),
    }
    issues: list[str] = []
    if plan.get("schema") != "sdr8266-rawburst018-prefill-preregistration/1":
        issues.append("unsupported preregistration schema")
    if (install.get("schema") != "sdr8266-rawburst018-prefill-installation/1" or
            install.get("result") != "PASS" or
            install.get("preregistration_sha256") != plan_hash or
            install.get("ports") != ports or
            install.get("usb_identity_sha256_by_alias") != identities or
            install.get("installation_order") != ["A", "C"]):
        issues.append("installation receipt does not bind PASS plan/map/order")
    if (restoration.get("schema") != "sdr8266-rawburst018-prefill-restoration/1" or
            restoration.get("result") != "PASS" or
            restoration.get("preregistration_sha256") != plan_hash or
            restoration.get("installation_receipt_sha256") != install_hash or
            restoration.get("ports") != ports or
            restoration.get("usb_identity_sha256_by_alias") != identities or
            restoration.get("restoration_order") != ["A", "C"] or
            restoration.get("restored_profiles_verified") is not True or
            restoration.get("all_devices_radio_off_verified") is not True):
        issues.append("restoration receipt does not bind the exact plan/install and PASS gates")

    steps = restoration.get("steps", [])
    if [item.get("board_alias") for item in steps] != ["A", "C"]:
        issues.append("restoration steps are missing or out of order")
    checked_steps: list[dict[str, Any]] = []
    for alias, step in zip(("A", "C"), steps):
        artifact = plan.get("artifacts", {}).get(f"restore_{alias}", {})
        image_path = _repo_path(artifact.get("image_file", ""))
        receipt_path = _repo_path(artifact.get("receipt_file", ""))
        expected_profile = plan.get("receiver_profiles_before_install", {}).get(alias, {})
        flash = step.get("flash", {})
        status = step.get("post_restore_status", {})
        info = status.get("firmware", {})
        step_issues: list[str] = []
        for path, expected_hash, label in (
                (image_path, artifact.get("image_sha256"), "restore image"),
                (receipt_path, artifact.get("receipt_sha256"), "restore build receipt")):
            if not path.is_file() or _hash(path) != expected_hash:
                step_issues.append(f"{label} hash mismatch")
        if (step.get("result") != "PASS" or step.get("port") != ports[alias] or
                step.get("usb_identity_sha256") != identities[alias] or
                flash.get("image_sha256") != artifact.get("image_sha256") or
                flash.get("readback_sha256") != artifact.get("image_sha256") or
                flash.get("readback_bytes") != artifact.get("image_bytes") or
                flash.get("write_verify") != "PASS" or
                status.get("radio_off_verified") is not True or
                info.get("version") != expected_profile.get("version") or
                info.get("cpu_mhz") != expected_profile.get("cpu_mhz") or
                status.get("host_baud") != expected_profile.get("baud") or
                info.get("channel") != 0 or info.get("rx_pll_offset_units") != 0 or
                info.get("map_safe") is not True):
            step_issues.append("exact readback or restored status/profile mismatch")
        checked_steps.append({"board_alias": alias,
                              "artifact_sha256": artifact.get("image_sha256"),
                              "readback_sha256": flash.get("readback_sha256"),
                              "post_restore_version": info.get("version"),
                              "result": "PASS" if not step_issues else "FAIL",
                              "issues": step_issues})
        issues.extend(f"Board {alias}: {problem}" for problem in step_issues)

    final = restoration.get("final_safe_off_status", {})
    for alias in "ABC":
        state = final.get(alias, {})
        info = state.get("firmware", {})
        if (state.get("radio_off_verified") is not True or
                state.get("device_alias") != f"Board {alias}" or
                state.get("port") != ports[alias] or
                state.get("usb_identity_sha256") != identities[alias] or
                info.get("chip") != "ESP8266EX" or
                info.get("flash_bytes") != 4_194_304 or
                info.get("radio") != "off"):
            issues.append(f"Board {alias} lacks a verified final radio-off profile")
        if alias in "AC" and (
                info.get("rx_pll_offset_units") != 0 or info.get("channel") != 0):
            issues.append(f"Board {alias} final RX center/channel is not restored")
        if alias in "AC":
            expected_profile = plan.get("receiver_profiles_before_install", {}).get(alias, {})
            if (info.get("version") != expected_profile.get("version") or
                    info.get("cpu_mhz") != expected_profile.get("cpu_mhz") or
                    state.get("host_baud") != expected_profile.get("baud")):
                issues.append(f"Board {alias} final restore profile differs from preregistration")
        if alias == "B" and (
                info.get("version") != "0.1.18" or
                info.get("shutdown_checks_passed") is not True or
                info.get("tx_clock_readback") is not False):
            issues.append("Board B TX shutdown readbacks are incomplete")

    run_order = _read(run_order_path)
    run_order_hash = _hash(run_order_path)
    if (run_order.get("schema") != "sdr8266-rawburst018-prefill-run-order/1" or
            run_order.get("preregistration_sha256") != plan_hash or
            run_order.get("installation_receipt_sha256") != install_hash or
            run_order.get("usb_identity_sha256_by_alias") != identities or
            restoration.get("run_order_sha256") != run_order_hash):
        issues.append("run-order/restoration evidence link does not match")

    return {
        "schema": "sdr8266-rawburst018-prefill-restoration-verification/1",
        "mission": "SDR8266-RX-001", "claim_class": "INDEPENDENT-RESTORATION-VERIFICATION",
        "result": "PASS" if not issues else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_sha256": plan_hash,
        "installation_receipt_sha256": install_hash,
        "run_order_sha256": run_order_hash,
        "restoration_receipt_sha256": _hash(restoration_path),
        "ports": ports, "usb_identity_sha256_by_alias": identities,
        "restoration_steps": checked_steps,
        "final_radio_off_profiles_checked": list("ABC"),
        "issues": issues,
        "scope": "Independent evidence-file, artifact/readback SHA, profile, center and radio-off receipt check; performs no hardware operation.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--restoration-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.preregistration, args.installation_receipt,
                        args.run_order, args.restoration_receipt)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
