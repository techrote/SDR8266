#!/usr/bin/env python3
"""Record a bounded receiver recovery when a legacy status omits its baud field.

This recovery does not change the frozen RAW32 experiment or its preregistration.
It restores Board A's exact preregistered image, verifies a full flash readback,
and records the baud used for the status probe separately from firmware fields.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

import install_raw32_matched_receivers as installer  # noqa: E402
import restore_raw32_matched_receivers as frozen_restore  # noqa: E402
from sdr8266.rawburst_capture import emergency_rawburst_off, identify_rawburst_port  # noqa: E402
from sdr8266.serialbench import validate_candidate_fingerprint  # noqa: E402


def _legacy_baud_evidence(alias: str, info: dict[str, Any],
                          baseline_info: dict[str, Any], probe_baud: int) -> str:
    """Validate a firmware baud field or the known 0.1.3 legacy omission."""
    reported = info.get("serial_baud")
    if reported is not None:
        if reported != probe_baud:
            raise ValueError(f"Board {alias} firmware-reported serial baud mismatch")
        return "FIRMWARE_REPORTED"
    if (alias == "A" and info.get("version") == "0.1.3" and probe_baud == 115200 and
            "serial_baud" not in baseline_info):
        return "UNAVAILABLE_LEGACY_PROFILE; status response received at probe baud"
    raise ValueError(f"Board {alias} has no acceptable firmware serial-baud evidence")


def _valid_a_profile(info: dict[str, Any]) -> bool:
    return (info.get("firmware") == "sdr8266-rawburst" and
            info.get("version") == "0.1.3" and
            info.get("chip") == "ESP8266EX" and
            info.get("flash_bytes") == 4_194_304 and
            info.get("cpu_mhz") == 80 and
            info.get("channel") == 0 and
            info.get("rx_pll_offset_units") == 0 and
            info.get("map_safe") is True and
            info.get("radio") == "off")


def _validate_run_order(run_order: dict[str, Any], ports: dict[str, str],
                        identities: dict[str, str],
                        implementation_hashes: dict[str, str]) -> None:
    expected_schedule = ["A", "C", "C", "A", "A", "C"]
    captures = run_order.get("captures", [])
    if (run_order.get("schema") != "sdr8266-raw32-matched-receiver-run-order/1" or
            run_order.get("result") != "PASS" or
            run_order.get("usb_identity_sha256_by_alias") != identities or
            run_order.get("implementation_file_sha256") != implementation_hashes or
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
        raise ValueError("run-order receipt is incomplete or differs from the frozen device map")


def recover(preregistration: Path, installation_receipt_path: Path,
            failed_restoration_path: Path, run_order_path: Path,
            output: Path) -> dict[str, Any]:
    plan = installer._read_json(preregistration)
    installer._validate_plan(preregistration, plan)
    ports = installer._validate_hardware_map(plan)
    identities = installer._identities(plan)
    installer._repo_relative(preregistration, "preregistration")
    installer._repo_relative(installation_receipt_path, "installation receipt")
    installer._repo_relative(failed_restoration_path, "failed restoration receipt")
    installer._repo_relative(run_order_path, "run-order receipt")
    installer._repo_relative(output, "recovery receipt")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite recovery receipt: {output}")

    installation = installer._read_json(installation_receipt_path)
    frozen_restore._validate_installation_receipt(
        installation_receipt_path, preregistration, plan, installation)
    if installation.get("result") != "PASS":
        raise ValueError("recovery requires the passing preregistered installation receipt")
    failed = installer._read_json(failed_restoration_path)
    run_order = installer._read_json(run_order_path)
    _validate_run_order(run_order, ports, identities,
                        plan["implementation_file_sha256"])
    if (failed.get("schema") != "sdr8266-raw32-matched-receiver-restoration/1" or
            failed.get("result") != "FAIL" or
            failed.get("preregistration_sha256") != installer._hash(preregistration) or
            failed.get("installation_receipt_sha256") != installer._hash(installation_receipt_path) or
            failed.get("run_order_sha256") != installer._hash(run_order_path) or
            failed.get("usb_identity_sha256_by_alias") != identities or
            failed.get("restoration_errors", {}).get("A", {}).get("message") !=
            "Board A restored firmware/status profile did not pass" or
            failed.get("restorations", {}).get("C", {}).get("result") != "PASS" or
            failed.get("all_devices_radio_off_verified") is not True):
        raise ValueError("failed restoration receipt does not match the known legacy baud gate")
    if (run_order.get("preregistration_sha256") != installer._hash(preregistration) or
            run_order.get("installation_receipt_sha256") != installer._hash(installation_receipt_path)):
        raise ValueError("run-order receipt does not match the frozen experiment chain")

    expected_bauds = {
        "A": int(plan["receivers"]["A"]["serial_baud_at_preflight"]),
        "C": int(plan["receivers"]["C"]["serial_baud_at_preflight"]),
    }
    baseline_a = installation["status_snapshots"]["A"]["firmware"]
    pre_status: dict[str, Any] | None = None
    source_pre: dict[str, Any] | None = None
    restored_a: dict[str, Any] | None = None
    failure: dict[str, str] | None = None
    try:
        validate_candidate_fingerprint(ports["A"], identities["A"])
        pre_off = emergency_rawburst_off(ports["A"], expected_bauds["A"])
        pre_status = pre_off.get("firmware", {})
        if (pre_off.get("radio_off_verified") is not True or
                not _valid_a_profile(pre_status)):
            raise RuntimeError("Board A recovery preflight did not confirm its original off profile")
        source_pre = installer._source_status(
            ports["B"], action="estop", identity_sha256=identities["B"])
        if source_pre.get("radio_off_verified") is not True:
            raise RuntimeError("Board B source was not verified stopped before restoration")

        artifact = plan["artifacts"]["restore_A"]
        image = installer._repo_file(artifact["image_file"])
        build_receipt_path = installer._repo_file(artifact["receipt_file"])
        build_receipt = installer._read_json(build_receipt_path)
        if (installer._hash(image) != artifact["image_sha256"] or
                image.stat().st_size != artifact["image_bytes"] or
                installer._hash(build_receipt_path) != artifact["receipt_sha256"] or
                build_receipt.get("result") != "PASS" or
                build_receipt.get("image_header_and_checksum") != "PASS" or
                build_receipt.get("sha256") != artifact["image_sha256"] or
                build_receipt.get("bytes") != artifact["image_bytes"]):
            raise RuntimeError("Board A preregistered restoration image/build receipt failed integrity")

        flash_id = frozen_restore._flash_id_4m(ports["A"], identities["A"])
        installer._esptool(
            ports["A"], "write_flash", "--verify", "--flash_size", "keep", "0x0", str(image),
            identity_sha256=identities["A"])
        with tempfile.TemporaryDirectory(prefix="sdr8266-raw32-legacy-recovery-") as directory:
            readback = Path(directory) / "board-a-readback.bin"
            installer._esptool(
                ports["A"], "read_flash", "0x0", f"0x{image.stat().st_size:X}", str(readback),
                identity_sha256=identities["A"])
            readback_bytes = readback.stat().st_size
            readback_sha = installer._hash(readback)
        if (readback_bytes != image.stat().st_size or
                readback_sha != artifact["image_sha256"]):
            raise RuntimeError("Board A recovery full-image readback length/SHA-256 mismatch")

        validate_candidate_fingerprint(ports["A"], identities["A"])
        status = identify_rawburst_port(ports["A"], baud=expected_bauds["A"])
        baud_evidence = _legacy_baud_evidence("A", status, baseline_a, expected_bauds["A"])
        if not _valid_a_profile(status):
            raise RuntimeError("Board A restored identity/profile/center/radio-off gate failed")
        restored_a = {
            "result": "PASS", "board_alias": "A", "port": ports["A"],
            "usb_identity_sha256": identities["A"],
            "image_file": artifact["image_file"],
            "image_sha256": artifact["image_sha256"],
            "image_bytes": artifact["image_bytes"],
            "write_verify": "PASS", "flash_id": flash_id,
            "readback_bytes": readback_bytes, "readback_sha256": readback_sha,
            "status_probe_baud": expected_bauds["A"],
            "firmware_serial_baud": status.get("serial_baud"),
            "serial_baud_evidence": baud_evidence,
            "post_restore_status": status,
            "radio_off_verified": True, "centered": True,
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
    except (Exception, KeyboardInterrupt) as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}

    final = installer._safe_final(
        ports, {"A": [115200], "C": [expected_bauds["C"]]}, identities)
    all_off = all(final.get(alias, {}).get("radio_off_verified") is True for alias in "ABC")
    c_existing = failed.get("restorations", {}).get("C", {})
    c_artifact = plan["artifacts"]["restore_C"]
    c_status = c_existing.get("post_restore_status", {})
    c_restore_valid = (
        c_existing.get("result") == "PASS" and
        c_existing.get("port") == ports["C"] and
        c_existing.get("usb_identity_sha256") == identities["C"] and
        c_existing.get("image_sha256") == c_artifact["image_sha256"] and
        c_existing.get("readback_sha256") == c_artifact["image_sha256"] and
        c_existing.get("readback_bytes") == c_artifact["image_bytes"] and
        c_existing.get("write_verify") == "PASS" and
        c_status.get("firmware") == "sdr8266-rawburst" and
        c_status.get("version") == "0.1.5" and
        c_status.get("chip") == "ESP8266EX" and
        c_status.get("flash_bytes") == 4_194_304 and
        c_status.get("cpu_mhz") == 160 and
        c_status.get("serial_baud") == expected_bauds["C"] and
        c_status.get("channel") == 0 and c_status.get("rx_pll_offset_units") == 0 and
        c_status.get("map_safe") is True and c_status.get("radio") == "off" and
        final.get("C", {}).get("firmware", {}).get("version") == "0.1.5")
    result = ("PASS" if restored_a is not None and c_restore_valid and all_off and
              failure is None else "FAIL")
    receipt = {
        "schema": "sdr8266-raw32-matched-receiver-legacy-baud-recovery/1",
        "mission": "SDR8266-RX-001", "result": result,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": installer._repo_relative(preregistration, "preregistration"),
        "preregistration_sha256": installer._hash(preregistration),
        "implementation_file_sha256": plan["implementation_file_sha256"],
        "installation_receipt_file": installer._repo_relative(
            installation_receipt_path, "installation receipt"),
        "installation_receipt_sha256": installer._hash(installation_receipt_path),
        "failed_restoration_receipt_file": installer._repo_relative(
            failed_restoration_path, "failed restoration receipt"),
        "failed_restoration_receipt_sha256": installer._hash(failed_restoration_path),
        "run_order_file": installer._repo_relative(run_order_path, "run-order receipt"),
        "run_order_sha256": installer._hash(run_order_path),
        "usb_identity_sha256_by_alias": identities,
        "recovered_board_A": restored_a,
        "preserved_board_C_restoration": {
            "result": "PASS" if c_restore_valid else "FAIL",
            "source_restoration_receipt": installer._repo_relative(
                failed_restoration_path, "failed restoration receipt"),
            "image_sha256": c_existing.get("image_sha256"),
            "readback_sha256": c_existing.get("readback_sha256"),
            "readback_bytes": c_existing.get("readback_bytes"),
        },
        "pre_recovery_status": {"A": pre_status, "B": source_pre},
        "final_status": final,
        "all_devices_radio_off_verified": all_off,
        "failure": failure,
        "scope": (
            "Restoration recovery only. The frozen experiment and original failed receipt are "
            "preserved. Board A 0.1.3 omits serial_baud; 115200 is recorded as the host INFO "
            "probe baud and is not represented as a firmware-reported value."),
    }
    installer._write_json(output, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--failed-restoration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        receipt = recover(args.preregistration, args.installation_receipt,
                          args.failed_restoration, args.run_order, args.output)
    except Exception as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0 if receipt["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
