#!/usr/bin/env python3
"""Identity-bound 0.1.9 installation with a durable pre-flash checkpoint."""

from __future__ import annotations

import argparse
import hashlib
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
from sdr8266.rawburst_capture import (  # noqa: E402
    emergency_rawburst_off, identify_rawburst_port,
)
from sdr8266.rawburst019 import (  # noqa: E402
    emergency_rawburst019_off, identify_rawburst019_port,
)
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402

INSTALL_SCHEMA = "sdr8266-rawburst019-ready-go-installation/1"


def _source_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return hashlib.sha256(text.replace("\r\n", "\n").replace("\r", "\n").encode()).hexdigest().upper()


def _repo_path(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise ValueError(f"{label} must be inside the repository") from exc
    return resolved


def _ports(plan: dict[str, Any]) -> dict[str, str]:
    values = {"A": plan["receivers"]["A"]["port_at_preflight"],
              "B": plan["source_profile"]["port_at_preflight"],
              "C": plan["receivers"]["C"]["port_at_preflight"]}
    if len({value.casefold() for value in values.values()}) != 3:
        raise ValueError("preregistered A/B/C ports are not distinct")
    return values


def _identities(plan: dict[str, Any]) -> dict[str, str]:
    values = {"A": plan["receivers"]["A"]["usb_identity_sha256"],
              "B": plan["source_profile"]["usb_identity_sha256"],
              "C": plan["receivers"]["C"]["usb_identity_sha256"]}
    if any(not isinstance(value, str) or len(value) != 64 for value in values.values()):
        raise ValueError("preregistration is missing one or more USB identity fingerprints")
    if len(set(values.values())) != 3:
        raise ValueError("preregistered A/B/C USB identities are not distinct")
    return values


def _validate_plan(path: Path, plan: dict[str, Any], *, live: bool) -> tuple[dict[str, str], dict[str, str]]:
    if (plan.get("schema") != "sdr8266-rawburst019-ready-go-preregistration/1" or
            plan.get("result") != "NOT-RUN"):
        raise ValueError("installation requires the frozen NOT-RUN 0.1.9 preregistration")
    ports, identities = _ports(plan), _identities(plan)
    baseline_ref = plan.get("identity_baseline_plan")
    baseline_path = _repo_file(baseline_ref["file"])
    if not baseline_path.is_file() or _hash(baseline_path) != baseline_ref.get("sha256"):
        raise ValueError("identity baseline plan is missing or changed")
    baseline = _read_json(baseline_path)
    expected_identities = {
        "A": baseline["receivers"]["A"]["usb_identity_sha256"],
        "B": baseline["source_profile"]["usb_identity_sha256"],
        "C": baseline["receivers"]["C"]["usb_identity_sha256"],
    }
    if identities != expected_identities:
        raise ValueError("fresh preflight identities do not match the durable A/B/C board identity baseline")

    collection_ref = plan["preflight_collection_receipt"]
    collection_path = _repo_file(collection_ref["file"])
    if not collection_path.is_file() or _hash(collection_path) != collection_ref["sha256"]:
        raise ValueError("fresh preflight collection receipt changed")
    collection = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("selected_ports") != ports or
            collection.get("usb_identity_sha256_by_alias") != identities or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True):
        raise ValueError("fresh preflight collection does not bind the selected safe-off A/B/C map")
    receipts = plan.get("preflight_receipts")
    if not isinstance(receipts, dict) or set(receipts) != set("ABC"):
        raise ValueError("plan must bind all three fresh preflight board receipts")
    for alias in "ABC":
        item = receipts[alias]
        receipt_path = _repo_file(item["file"])
        if not receipt_path.is_file() or _hash(receipt_path) != item["sha256"]:
            raise ValueError(f"Board {alias} fresh preflight receipt changed")
        receipt = _read_json(receipt_path)
        if (receipt.get("result") != "PASS" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != ports[alias] or
                receipt.get("usb_identity_sha256") != identities[alias] or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                receipt.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} preflight is not an exact safe-off identity receipt")

    implementation = plan.get("implementation_file_sha256")
    if not isinstance(implementation, dict) or not implementation:
        raise ValueError("plan has no frozen implementation hash set")
    for relative, expected in implementation.items():
        source = _repo_file(relative)
        if not source.is_file() or _source_hash(source) != expected:
            raise ValueError(f"preregistered implementation changed: {relative}")

    map_ref = plan.get("raw32_map_receipt")
    map_path = _repo_file(map_ref["file"])
    if not map_path.is_file() or _hash(map_path) != map_ref["sha256"]:
        raise ValueError("0.1.9 linked-map receipt changed")
    map_receipt = _read_json(map_path)
    target = plan["artifacts"]["rawburst019_target"]
    target_path = _repo_file(target["image_file"])
    target_receipt_path = _repo_file(target["receipt_file"])
    if (not target_path.is_file() or not target_receipt_path.is_file() or
            _hash(target_path) != target["image_sha256"] or
            _hash(target_receipt_path) != target["receipt_sha256"]):
        raise ValueError("0.1.9 target binary or build receipt changed")
    build = _read_json(target_receipt_path)
    settings = build.get("settings", {})
    if (build.get("schema") != "sdr8266-rawburst019-build-receipt/1" or
            build.get("result") != "PASS" or build.get("sha256") != target["image_sha256"] or
            build.get("bytes") != target_path.stat().st_size or
            build.get("specimen") != "rx-rawburst-raw32-prepare-go-0.1.9" or
            settings.get("raw32_prepare_go") is not True or
            settings.get("ready_lease_ms") != 1500 or
            build.get("linked_map_receipt_sha256") != map_ref["sha256"] or
            map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != build.get("elf_sha256")):
        raise ValueError("0.1.9 target/build/map evidence does not match the frozen PREPARE/GO profile")

    for alias in ("A", "C"):
        item = plan["artifacts"][f"restore_{alias}"]
        image, receipt = _repo_file(item["image_file"]), _repo_file(item["receipt_file"])
        if (not image.is_file() or not receipt.is_file() or
                _hash(image) != item["image_sha256"] or _hash(receipt) != item["receipt_sha256"]):
            raise ValueError(f"Board {alias} exact restoration artifact changed")
        build_receipt = _read_json(receipt)
        if (build_receipt.get("result") != "PASS" or
                build_receipt.get("sha256") != item["image_sha256"] or
                build_receipt.get("bytes") != image.stat().st_size):
            raise ValueError(f"Board {alias} restoration build receipt does not bind its exact image")
    if live:
        for alias in "ABC":
            validate_candidate_fingerprint(ports[alias], identities[alias])
    return ports, identities


def _receiver_status(alias: str, port: str, identity: str, *, version: str,
                     baud: int) -> dict[str, Any]:
    validate_candidate_fingerprint(port, identity)
    info = (identify_rawburst019_port(
        port, baud=baud, expected_usb_identity_sha256=identity)
        if version == "0.1.9" else identify_rawburst_port(port, baud=baud))
    if (info.get("firmware") != "sdr8266-rawburst" or info.get("version") != version or
            info.get("chip") != "ESP8266EX" or info.get("flash_bytes") != 4_194_304 or
            info.get("cpu_mhz") != (160 if version == "0.1.5" else 80) or
            info.get("radio") != "off" or info.get("channel") != 0 or
            info.get("rx_pll_offset_units") != 0 or info.get("map_safe") is not True):
        raise RuntimeError(f"Board {alias} failed the centered/off rawburst {version} status gate")
    if version == "0.1.9" and (info.get("raw32_prepare_go") is not True or
                               info.get("raw32_ready_lease_ms") != 1500):
        raise RuntimeError(f"Board {alias} lacks the exact 0.1.9 PREPARE/GO identity")
    return {"result": "PASS", "device_alias": f"Board {alias}", "port": port,
            "host_baud": baud, "usb_identity_sha256": identity,
            "firmware": info, "radio_off_verified": True}


def _safe_final(ports: dict[str, str], identities: dict[str, str]) -> dict[str, Any]:
    final: dict[str, Any] = {}
    for alias in ("A", "C"):
        attempts = []
        for baud in (115200, 460800):
            try:
                validate_candidate_fingerprint(ports[alias], identities[alias])
                try:
                    off = emergency_rawburst019_off(
                        ports[alias], baud=baud,
                        expected_usb_identity_sha256=identities[alias])
                    version = "0.1.9"
                except Exception as error019:
                    attempts.append({"baud": baud, "profile": "0.1.9",
                                     "result": "NOT-ADMITTED", "message": str(error019)})
                    validate_candidate_fingerprint(ports[alias], identities[alias])
                    off = emergency_rawburst_off(ports[alias], baud=baud)
                    version = off.get("firmware", {}).get("version")
                info = off.get("firmware", {})
                validate_candidate_fingerprint(ports[alias], identities[alias])
                checked = (identify_rawburst019_port(
                    ports[alias], baud=baud,
                    expected_usb_identity_sha256=identities[alias])
                    if version == "0.1.9" else identify_rawburst_port(ports[alias], baud=baud))
                final[alias] = {
                    "result": "PASS" if checked.get("radio") == "off" and
                             checked.get("rx_pll_offset_units") == 0 else "FAIL",
                    "device_alias": f"Board {alias}", "port": ports[alias],
                    "usb_identity_sha256": identities[alias], "host_baud": baud,
                    "off_command": off, "firmware": checked,
                    "radio_off_verified": checked.get("radio") == "off" and
                                          checked.get("rx_pll_offset_units") == 0,
                    "attempts": attempts,
                }
                break
            except (Exception, KeyboardInterrupt) as exc:
                attempts.append({"baud": baud, "result": "FAIL",
                                 "type": type(exc).__name__, "message": str(exc)})
        else:
            final[alias] = {"result": "FAIL", "device_alias": f"Board {alias}",
                            "port": ports[alias],
                            "usb_identity_sha256": identities[alias],
                            "radio_off_verified": False, "attempts": attempts}
    try:
        final["B"] = _source_status(ports["B"], action="estop",
                                    identity_sha256=identities["B"])
    except (Exception, KeyboardInterrupt) as exc:
        final["B"] = {"result": "FAIL", "device_alias": "Board B",
                      "port": ports["B"], "usb_identity_sha256": identities["B"],
                      "radio_off_verified": False,
                      "failure": {"type": type(exc).__name__, "message": str(exc)}}
    return final


def _checkpoint(path: Path, receipt: dict[str, Any]) -> None:
    receipt["updated_utc"] = datetime.now(timezone.utc).isoformat()
    _write_json(path, receipt)


def install(preregistration: Path, output: Path) -> dict[str, Any]:
    preregistration = _repo_path(preregistration, "preregistration")
    output = _repo_path(output, "installation checkpoint")
    if output.exists():
        raise FileExistsError(f"refusing to restart installation with existing checkpoint: {output}")
    plan = _read_json(preregistration)
    ports, identities = _validate_plan(preregistration, plan, live=True)
    profiles = plan["receiver_profiles_before_install"]
    target = plan["artifacts"]["rawburst019_target"]

    # Complete read-only preflight before making the durable RUNNING receipt.
    initial: dict[str, Any] = {}
    for alias in ("A", "C"):
        profile = profiles[alias]
        initial[alias] = _receiver_status(
            alias, ports[alias], identities[alias],
            version=profile["version"], baud=profile["baud"])
    initial["B"] = _source_status(
        ports["B"], action="status", identity_sha256=identities["B"])
    if initial["B"].get("radio_off_verified") is not True:
        raise RuntimeError("Board B was not positively identified and safely off at install preflight")

    receipt: dict[str, Any] = {
        "schema": INSTALL_SCHEMA, "mission": "SDR8266-RX-001", "result": "RUNNING",
        "created_utc": datetime.now(timezone.utc).isoformat(), "phase": "PRE-FLASH-COMPLETE",
        "preregistration_file": preregistration.relative_to(ROOT).as_posix(),
        "preregistration_sha256": _hash(preregistration), "ports": ports,
        "usb_identity_sha256_by_alias": identities,
        "installation_order": ["A", "C"], "in_progress_board": None,
        "steps": [], "status_snapshots": {"initial": initial},
        "target_image_file": target["image_file"],
        "target_image_sha256": target["image_sha256"],
        "target_receipt_sha256": target["receipt_sha256"],
        "restore_image_sha256_by_alias": {
            alias: plan["artifacts"][f"restore_{alias}"]["image_sha256"]
            for alias in ("A", "C")},
        "failure": None,
        "scope": "Exact target app images written with esptool verify and full image-length readback; this is not a full-flash backup.",
    }
    _checkpoint(output, receipt)  # Must exist before the first flash command.
    failure: dict[str, Any] | None = None
    try:
        for sequence, alias in enumerate(("A", "C"), start=1):
            receipt["phase"] = "FLASHING"
            receipt["in_progress_board"] = alias
            _checkpoint(output, receipt)
            profile = profiles[alias]
            before = _receiver_status(
                alias, ports[alias], identities[alias],
                version=profile["version"], baud=profile["baud"])
            flash = _install_image(ports[alias], target, identities[alias])
            installed = _receiver_status(
                alias, ports[alias], identities[alias], version="0.1.9", baud=115200)
            source = _source_status(
                ports["B"], action="status", identity_sha256=identities["B"])
            if source.get("radio_off_verified") is not True:
                raise RuntimeError("Board B source was not verified off after receiver flash")
            receipt["steps"].append({
                "sequence": sequence, "board_alias": alias, "port": ports[alias],
                "usb_identity_sha256": identities[alias], "pre_install_status": before,
                "flash": flash, "post_install_status": installed,
                "source_status": source, "result": "PASS",
            })
            receipt["phase"] = "BOARD-VERIFIED"
            receipt["in_progress_board"] = None
            _checkpoint(output, receipt)
        receipt["status_snapshots"]["installed"] = {
            alias: _receiver_status(alias, ports[alias], identities[alias],
                                    version="0.1.9", baud=115200)
            for alias in ("A", "C")}
        receipt["status_snapshots"]["source"] = _source_status(
            ports["B"], action="status", identity_sha256=identities["B"])
        if receipt["status_snapshots"]["source"].get("radio_off_verified") is not True:
            raise RuntimeError("Board B source did not finish installation radio-off")
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}

    receipt["phase"] = "SAFE-OFF-VERIFY"
    receipt["in_progress_board"] = None
    receipt["failure"] = failure
    _checkpoint(output, receipt)
    final = _safe_final(ports, identities)
    all_off = all(final.get(alias, {}).get("radio_off_verified") is True for alias in "ABC")
    installed_profiles = all(
        final.get(alias, {}).get("radio_off_verified") is True and
        final.get(alias, {}).get("firmware", {}).get("version") == "0.1.9" and
        final.get(alias, {}).get("host_baud") == 115200 for alias in ("A", "C"))
    receipt["final_safe_off_status"] = final
    receipt["all_devices_radio_off_verified"] = all_off
    receipt["installed_profiles_verified"] = installed_profiles
    receipt["result"] = ("PASS" if failure is None and all_off and installed_profiles
                         else "FAIL")
    receipt["phase"] = "COMPLETE" if receipt["result"] == "PASS" else "FAILED-SAFE-OFF-ATTEMPTED"
    _checkpoint(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = install(args.preregistration, args.output)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
