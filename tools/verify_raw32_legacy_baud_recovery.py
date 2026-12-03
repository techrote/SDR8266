#!/usr/bin/env python3
"""Independently verify the legacy-baud RAW32 receiver recovery receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    resolved = (path if path.is_absolute() else root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("receipt file reference escapes the repository")
    return resolved


def verify(preregistration_path: Path, installation_path: Path,
           failed_restoration_path: Path, run_order_path: Path,
           recovery_path: Path) -> dict[str, Any]:
    root = preregistration_path.resolve().parents[3]
    plan = _json(preregistration_path)
    installation = _json(installation_path)
    failed = _json(failed_restoration_path)
    run_order = _json(run_order_path)
    recovery = _json(recovery_path)
    prereg_hash = _hash(preregistration_path)
    identities = {
        "A": plan["receivers"]["A"]["usb_identity_sha256"],
        "B": plan["source_profile"]["usb_identity_sha256"],
        "C": plan["receivers"]["C"]["usb_identity_sha256"],
    }
    ports = {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }
    if (plan.get("schema") != "sdr8266-raw32-matched-receiver-preregistration/1" or
            plan.get("result") != "NOT-RUN" or len(set(identities.values())) != 3):
        raise ValueError("unsupported or incomplete preregistration")
    for relative, expected_hash in plan.get("implementation_file_sha256", {}).items():
        source = _resolve(root, relative)
        if not source.is_file() or _hash(source) != expected_hash:
            raise ValueError(f"frozen implementation source hash mismatch: {relative}")
    for reference in plan.get("preflight_receipts", {}).values():
        source = _resolve(root, reference.get("file"))
        if not source.is_file() or _hash(source) != reference.get("sha256"):
            raise ValueError("preregistered preflight receipt hash mismatch")
    map_reference = plan.get("raw32_map_receipt", {})
    map_path = _resolve(root, map_reference.get("file"))
    if (not map_path.is_file() or _hash(map_path) != map_reference.get("sha256") or
            _json(map_path).get("result") != "PASS"):
        raise ValueError("preregistered RAW32 map receipt failed verification")
    for artifact in plan.get("artifacts", {}).values():
        image = _resolve(root, artifact["image_file"])
        build_path = _resolve(root, artifact["receipt_file"])
        build = _json(build_path)
        if (not image.is_file() or _hash(image) != artifact["image_sha256"] or
                image.stat().st_size != artifact["image_bytes"] or
                _hash(build_path) != artifact["receipt_sha256"] or
                build.get("result") != "PASS" or
                build.get("sha256") != artifact["image_sha256"]):
            raise ValueError("preregistered firmware image/build receipt failed integrity")
    if (installation.get("schema") != "sdr8266-raw32-matched-receiver-installation/1" or
            installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != prereg_hash or
            installation.get("usb_identity_sha256_by_alias") != identities or
            installation.get("ports") != ports or
            installation.get("installation_order") != ["A", "C"] or
            installation.get("identity_chain_passed") is not True or
            installation.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation receipt is not bound to the preregistration")
    if (failed.get("schema") != "sdr8266-raw32-matched-receiver-restoration/1" or
            failed.get("result") != "FAIL" or
            failed.get("preregistration_sha256") != prereg_hash or
            failed.get("installation_receipt_sha256") != _hash(installation_path) or
            failed.get("run_order_sha256") != _hash(run_order_path) or
            failed.get("usb_identity_sha256_by_alias") != identities or
            failed.get("restoration_errors", {}).get("A", {}).get("message") !=
            "Board A restored firmware/status profile did not pass"):
        raise ValueError("original failed restoration record does not match the known gate failure")
    expected_schedule = ["A", "C", "C", "A", "A", "C"]
    captures = run_order.get("captures", [])
    if (run_order.get("schema") != "sdr8266-raw32-matched-receiver-run-order/1" or
            run_order.get("result") != "PASS" or
            run_order.get("preregistration_sha256") != prereg_hash or
            run_order.get("installation_receipt_sha256") != _hash(installation_path) or
            run_order.get("usb_identity_sha256_by_alias") != identities or
            run_order.get("implementation_file_sha256") != plan.get("implementation_file_sha256") or
            run_order.get("expected_schedule") != expected_schedule or
            run_order.get("completed_schedule") != expected_schedule or
            len(captures) != len(expected_schedule) or
            any(item.get("result") != "PASS" or
                item.get("sequence") != index or
                item.get("receiver_alias") != expected_schedule[index - 1] or
                item.get("receiver_port_at_preflight") != ports[expected_schedule[index - 1]] or
                item.get("receiver_usb_identity_sha256") != identities[expected_schedule[index - 1]] or
                item.get("source_alias") != "B" or
                item.get("source_port_at_preflight") != ports["B"] or
                item.get("source_usb_identity_sha256") != identities["B"] or
                item.get("capture_encoding") != "raw32" or
                item.get("sample_count") != 2048 or
                item.get("source_stop_verified") is not True or
                item.get("capture_end_checks", {}).get("changed") != 2048 or
                item.get("capture_end_checks", {}).get("outside") != 0 or
                item.get("capture_end_checks", {}).get("guard") != 0 or
                item.get("capture_end_checks", {}).get("radio_off") != 1
                for index, item in enumerate(captures, start=1))):
        raise ValueError("run-order receipt is not bound to the preregistration and installation")

    a_artifact = plan["artifacts"]["restore_A"]
    a_image = _resolve(root, a_artifact["image_file"])
    a_build_path = _resolve(root, a_artifact["receipt_file"])
    a_build = _json(a_build_path)
    a = recovery.get("recovered_board_A", {})
    a_status = a.get("post_restore_status", {})
    if (recovery.get("schema") != "sdr8266-raw32-matched-receiver-legacy-baud-recovery/1" or
            recovery.get("result") != "PASS" or
            recovery.get("preregistration_sha256") != prereg_hash or
            recovery.get("implementation_file_sha256") != plan.get("implementation_file_sha256") or
            recovery.get("installation_receipt_sha256") != _hash(installation_path) or
            recovery.get("failed_restoration_receipt_sha256") != _hash(failed_restoration_path) or
            recovery.get("run_order_sha256") != _hash(run_order_path) or
            recovery.get("usb_identity_sha256_by_alias") != identities):
        raise ValueError("recovery receipt does not bind the frozen evidence chain")
    if (not a_image.is_file() or _hash(a_image) != a_artifact["image_sha256"] or
            a_image.stat().st_size != a_artifact["image_bytes"] or
            _hash(a_build_path) != a_artifact["receipt_sha256"] or
            a_build.get("result") != "PASS" or
            a_build.get("sha256") != a_artifact["image_sha256"]):
        raise ValueError("Board A preregistered firmware artifact failed integrity")
    if (a.get("result") != "PASS" or a.get("board_alias") != "A" or
            a.get("port") != ports["A"] or a.get("usb_identity_sha256") != identities["A"] or
            a.get("image_sha256") != a_artifact["image_sha256"] or
            a.get("readback_sha256") != a_artifact["image_sha256"] or
            a.get("image_bytes") != a_artifact["image_bytes"] or
            a.get("readback_bytes") != a_artifact["image_bytes"] or
            a.get("write_verify") != "PASS" or
            a.get("status_probe_baud") != 115200 or
            a.get("firmware_serial_baud") is not None or
            a.get("serial_baud_evidence") !=
            "UNAVAILABLE_LEGACY_PROFILE; status response received at probe baud" or
            a_status.get("firmware") != "sdr8266-rawburst" or
            a_status.get("version") != "0.1.3" or a_status.get("chip") != "ESP8266EX" or
            a_status.get("flash_bytes") != 4_194_304 or a_status.get("cpu_mhz") != 80 or
            a_status.get("channel") != 0 or a_status.get("rx_pll_offset_units") != 0 or
            a_status.get("map_safe") is not True or a_status.get("radio") != "off" or
            "serial_baud" in a_status):
        raise ValueError("Board A recovery image/readback/legacy status checks failed")
    c_entry = failed.get("restorations", {}).get("C", {})
    c_artifact = plan["artifacts"]["restore_C"]
    c_summary = recovery.get("preserved_board_C_restoration", {})
    c_status = c_entry.get("post_restore_status", {})
    if (c_entry.get("result") != "PASS" or
            c_entry.get("port") != ports["C"] or
            c_entry.get("usb_identity_sha256") != identities["C"] or
            c_entry.get("image_sha256") != c_artifact["image_sha256"] or
            c_entry.get("readback_sha256") != c_artifact["image_sha256"] or
            c_entry.get("readback_bytes") != c_artifact["image_bytes"] or
            c_entry.get("write_verify") != "PASS" or
            c_status.get("firmware") != "sdr8266-rawburst" or
            c_status.get("version") != "0.1.5" or c_status.get("chip") != "ESP8266EX" or
            c_status.get("flash_bytes") != 4_194_304 or c_status.get("cpu_mhz") != 160 or
            c_status.get("serial_baud") != 460800 or c_status.get("channel") != 0 or
            c_status.get("rx_pll_offset_units") != 0 or c_status.get("map_safe") is not True or
            c_status.get("radio") != "off" or
            c_summary.get("result") != "PASS" or
            c_summary.get("image_sha256") != c_artifact["image_sha256"] or
            c_summary.get("readback_sha256") != c_artifact["image_sha256"] or
            c_summary.get("readback_bytes") != c_artifact["image_bytes"]):
        raise ValueError("Board C's prior exact restoration evidence did not pass")

    final = recovery.get("final_status", {})
    for alias in "ABC":
        entry = final.get(alias, {})
        if (entry.get("port") != ports[alias] or
                entry.get("usb_identity_sha256") != identities[alias] or
                entry.get("result") != "PASS" or
                entry.get("radio_off_verified") is not True):
            raise ValueError(f"Board {alias} final identity/radio-off verification failed")
    final_a = final["A"].get("firmware", {})
    final_b = final["B"].get("firmware", {})
    final_c = final["C"].get("firmware", {})
    if (final_a.get("firmware") != "sdr8266-rawburst" or
            final_a.get("version") != "0.1.3" or final_a.get("chip") != "ESP8266EX" or
            final_a.get("flash_bytes") != 4_194_304 or final_a.get("cpu_mhz") != 80 or
            final_a.get("channel") != 0 or final_a.get("rx_pll_offset_units") != 0 or
            final_a.get("map_safe") is not True or final_a.get("radio") != "off" or
            final["A"].get("host_baud") != 115200 or
            final_c.get("firmware") != "sdr8266-rawburst" or
            final_c.get("version") != "0.1.5" or final_c.get("chip") != "ESP8266EX" or
            final_c.get("flash_bytes") != 4_194_304 or final_c.get("cpu_mhz") != 160 or
            final_c.get("serial_baud") != 460800 or final_c.get("channel") != 0 or
            final_c.get("rx_pll_offset_units") != 0 or final_c.get("map_safe") is not True or
            final_c.get("radio") != "off" or final["C"].get("host_baud") != 460800 or
            final_b.get("firmware") != "sdr8266-tx-fixed-2412" or
            final_b.get("version") != "0.1.18" or final_b.get("chip") != "ESP8266EX" or
            final_b.get("flash_bytes") != 4_194_304 or final_b.get("channel") != 0 or
            final_b.get("center_mhz") != 0 or final_b.get("tx_pll_offset_units") != 0 or
            final_b.get("radio") != "off" or
            final["B"].get("shutdown_checks_passed") is not True or
            final_b.get("tone_gate_off_readback") is not True or
            final_b.get("pbus_teardown_ok") is not True or
            final_b.get("manual_mode_off_readback") is not True or
            final_b.get("tx_clock_readback") is not False or
            final_b.get("wifi_off_readback") is not True or
            recovery.get("all_devices_radio_off_verified") is not True):
        raise ValueError("final restored profiles/source-off gate failed")

    return {
        "schema": "sdr8266-raw32-matched-receiver-legacy-baud-recovery-verification/1",
        "result": "PASS", "verified_utc": datetime.now(timezone.utc).isoformat(),
        "verification_tool_file": Path(__file__).resolve().relative_to(
            Path(__file__).resolve().parents[1]).as_posix(),
        "verification_tool_sha256": _hash(Path(__file__).resolve()),
        "preregistration_sha256": prereg_hash,
        "installation_receipt_sha256": _hash(installation_path),
        "failed_restoration_receipt_sha256": _hash(failed_restoration_path),
        "run_order_sha256": _hash(run_order_path),
        "recovery_receipt_sha256": _hash(recovery_path),
        "board_A_exact_image_readback": "PASS",
        "board_A_status_baud": "115200 host probe; unavailable in legacy firmware status",
        "board_C_exact_image_readback": "PASS (verified by original restoration receipt)",
        "all_boards_identity_and_radio_off": "PASS",
        "original_frozen_restoration_procedure": "FAIL; original receipt preserved",
        "scientific_disposition": "DESCRIPTIVE_ONLY; no source attribution inferred",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--failed-restoration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--recovery-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite verification receipt: {args.output}")
    try:
        report = verify(args.preregistration, args.installation_receipt,
                        args.failed_restoration, args.run_order, args.recovery_receipt)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
