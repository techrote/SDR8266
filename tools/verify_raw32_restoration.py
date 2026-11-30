#!/usr/bin/env python3
"""Independently verify the RAW32 batch's restoration and final safe-off chain."""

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


def _resolve(root: Path, reference: str | None) -> Path:
    if not isinstance(reference, str) or not reference:
        raise ValueError("a required repository file reference is missing")
    path = Path(reference)
    path = path if path.is_absolute() else root / path
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("evidence file reference escapes the repository")
    return resolved


def verify(preregistration_path: Path, installation_path: Path,
           restoration_path: Path, run_order_path: Path | None = None) -> dict[str, Any]:
    root = preregistration_path.resolve().parents[3]
    plan = _json(preregistration_path)
    installation = _json(installation_path)
    restoration = _json(restoration_path)
    if plan.get("schema") != "sdr8266-raw32-matched-receiver-preregistration/1":
        raise ValueError("unsupported RAW32 preregistration")
    prereg_hash = _hash(preregistration_path)
    for ref in plan.get("preflight_receipts", {}).values():
        file = _resolve(root, ref.get("file"))
        if not file.is_file() or _hash(file) != ref.get("sha256"):
            raise ValueError("preregistered status-only preflight hash mismatch")
    map_ref = plan.get("raw32_map_receipt", {})
    map_file = _resolve(root, map_ref.get("file"))
    if (not map_file.is_file() or _hash(map_file) != map_ref.get("sha256") or
            _json(map_file).get("result") != "PASS"):
        raise ValueError("preregistered RAW32 map receipt failed verification")
    for artifact in plan.get("artifacts", {}).values():
        image = _resolve(root, artifact.get("image_file"))
        receipt_file = _resolve(root, artifact.get("receipt_file"))
        receipt = _json(receipt_file)
        if (not image.is_file() or _hash(image) != artifact.get("image_sha256") or
                _hash(receipt_file) != artifact.get("receipt_sha256") or
                image.stat().st_size != artifact.get("image_bytes") or
                receipt.get("result") != "PASS" or
                receipt.get("sha256") != artifact.get("image_sha256")):
            raise ValueError("preregistered firmware image/receipt changed")

    expected_ports = {
        "A": plan["receivers"]["A"]["port_at_preflight"],
        "B": plan["source_profile"]["port_at_preflight"],
        "C": plan["receivers"]["C"]["port_at_preflight"],
    }
    identities = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    if (any(not isinstance(value, str) or len(value) != 64 for value in identities.values()) or
            len(set(identities.values())) != 3):
        raise ValueError("preregistered USB hardware identity fingerprints are incomplete")
    if (installation.get("schema") != "sdr8266-raw32-matched-receiver-installation/1" or
            installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != prereg_hash or
            installation.get("ports") != expected_ports or
            installation.get("usb_identity_sha256_by_alias") != identities or
            installation.get("installation_order") != ["A", "C"] or
            installation.get("identity_chain_passed") is not True or
            installation.get("all_devices_radio_off_verified") is not True):
        raise ValueError("installation receipt does not match the frozen device map")
    initial = installation.get("status_snapshots", {})
    for alias, version, baud in (("A", "0.1.3", 115200), ("C", "0.1.5", 460800)):
        status = initial.get(alias, {})
        info = status.get("firmware", {})
        if (status.get("port") != expected_ports[alias] or
                status.get("usb_identity_sha256") != identities[alias] or
                status.get("radio_off_verified") is not True or
                info.get("version") != version or info.get("radio") != "off" or
                status.get("host_baud") != baud):
            raise ValueError(f"installation baseline does not bind Board {alias}")
    initial_b = initial.get("B", {})
    if (initial_b.get("port") != expected_ports["B"] or
            initial_b.get("usb_identity_sha256") != identities["B"] or
            initial_b.get("radio_off_verified") is not True or
            initial_b.get("firmware", {}).get("version") != "0.1.18"):
        raise ValueError("installation baseline does not bind Board B")
    install_steps = installation.get("steps", [])
    if [item.get("board_alias") for item in install_steps] != ["A", "C"]:
        raise ValueError("installation receipt does not prove the ordered A/C image chain")
    raw32_hash = plan["artifacts"]["raw32_target"]["image_sha256"]
    for step, alias, other, other_version in zip(
            install_steps, ("A", "C"), ("C", "A"), ("0.1.5", "0.1.7")):
        other_status = step.get("other_receiver_status", {})
        if (step.get("port") != expected_ports[alias] or
                step.get("usb_identity_sha256") != identities[alias] or
                step.get("flash", {}).get("image_sha256") != raw32_hash or
                step.get("flash", {}).get("readback_sha256") != raw32_hash or
                step.get("pre_install_status", {}).get("usb_identity_sha256") != identities[alias] or
                step.get("post_install_status", {}).get("usb_identity_sha256") != identities[alias] or
                step.get("source_status", {}).get("usb_identity_sha256") != identities["B"] or
                other_status.get("port") != expected_ports[other] or
                other_status.get("usb_identity_sha256") != identities[other] or
                other_status.get("firmware", {}).get("version") != other_version or
                other_status.get("radio_off_verified") is not True):
            raise ValueError(f"installation step does not bind Board {alias}/{other} identities")
    install_rel = _resolve(root, restoration.get("installation_receipt_file"))
    if (install_rel != installation_path.resolve() or
            restoration.get("installation_receipt_sha256") != _hash(installation_path)):
        raise ValueError("restoration receipt links to a different installation receipt")

    if (restoration.get("schema") != "sdr8266-raw32-matched-receiver-restoration/1" or
            restoration.get("result") != "PASS" or
            restoration.get("preregistration_sha256") != prereg_hash or
            restoration.get("usb_identity_sha256_by_alias") != identities or
            restoration.get("receivers_restored_to_preregistered_profiles") is not True or
            restoration.get("all_devices_radio_off_verified") is not True):
        raise ValueError("restoration receipt did not pass the full safe-off gate")
    restorations = restoration.get("restorations", {})
    for alias, version, baud in (("A", "0.1.3", 115200), ("C", "0.1.5", 460800)):
        entry = restorations.get(alias, {})
        artifact = plan["artifacts"][f"restore_{alias}"]
        status = entry.get("post_restore_status", {})
        final = restoration.get("final_status", {}).get(alias, {})
        final_info = final.get("firmware", {})
        info = status
        if (entry.get("result") != "PASS" or entry.get("port") != expected_ports[alias] or
                entry.get("usb_identity_sha256") != identities[alias] or
                entry.get("image_sha256") != artifact["image_sha256"] or
                entry.get("readback_sha256") != artifact["image_sha256"] or
                entry.get("readback_bytes") != artifact["image_bytes"] or
                entry.get("write_verify") != "PASS" or
                info.get("firmware") != "sdr8266-rawburst" or
                info.get("version") != version or info.get("chip") != "ESP8266EX" or
                info.get("flash_bytes") != 4_194_304 or info.get("cpu_mhz") !=
                (80 if alias == "A" else 160) or info.get("serial_baud") != baud or
                info.get("channel") != 0 or info.get("rx_pll_offset_units") != 0 or
                info.get("map_safe") is not True or info.get("radio") != "off" or
                final.get("result") != "PASS" or final.get("radio_off_verified") is not True or
                final.get("usb_identity_sha256") != identities[alias] or
                final_info.get("version") != version or final_info.get("radio") != "off"):
            raise ValueError(f"Board {alias} restoration artifact/readback/status did not pass")

    final_b = restoration.get("final_status", {}).get("B", {})
    b_info = final_b.get("firmware", {})
    if (final_b.get("result") != "PASS" or final_b.get("port") != expected_ports["B"] or
            final_b.get("usb_identity_sha256") != identities["B"] or
            final_b.get("radio_off_verified") is not True or
            final_b.get("shutdown_checks_passed") is not True or
            b_info.get("version") != "0.1.18" or b_info.get("radio") != "off" or
            b_info.get("tone_gate_off_readback") is not True or
            b_info.get("tx_clock_readback") is not False or
            b_info.get("wifi_off_readback") is not True):
        raise ValueError("Board B source did not end stopped and radio-off")

    run_hash = None
    run_result = "NOT-RUN"
    if run_order_path is not None:
        run_order = _json(run_order_path)
        run_hash = _hash(run_order_path)
        if (run_order.get("preregistration_sha256") != prereg_hash or
                run_order.get("usb_identity_sha256_by_alias") != identities or
                restoration.get("run_order_sha256") != run_hash or
                restoration.get("run_order_file") != run_order_path.resolve().relative_to(root).as_posix()):
            raise ValueError("restoration receipt does not link to the supplied run-order evidence")
        if (run_order.get("installation_receipt_sha256") != _hash(installation_path) or
                run_order.get("installation_receipt_file") !=
                installation_path.resolve().relative_to(root).as_posix()):
            raise ValueError("run-order evidence links to a different installation receipt")
        run_result = str(run_order.get("result"))
        if run_result not in {"PASS", "FAIL"}:
            raise ValueError("run-order evidence has no terminal result")
    elif restoration.get("run_order_sha256") is not None:
        raise ValueError("restoration receipt references run-order evidence that was not supplied")

    return {
        "schema": "sdr8266-raw32-restoration-independent-verification/1",
        "claim_class": "INDEPENDENT-PHYSICAL-RESTORATION-VERIFICATION",
        "result": "PASS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_sha256": prereg_hash,
        "installation_receipt_sha256": _hash(installation_path),
        "restoration_receipt_sha256": _hash(restoration_path),
        "run_order_sha256": run_hash,
        "capture_run_result": run_result,
        "session_safe_off_and_restoration": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY" if run_result == "PASS" else "NOT-QUALIFIED",
        "verified_ports": expected_ports,
        "verified_restored_profiles": {"A": "rawburst 0.1.3 / 80 MHz / 115200",
                                       "C": "rawburst 0.1.5 / 160 MHz / 460800",
                                       "B": "TX 0.1.18 stopped / radio off"},
        "interpretation_limit": (
            "This verifies restoration image bytes, profile and final software-reported radio-off states. "
            "It is not an independent RF measurement and does not alter the capture run's scientific disposition."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--installation-receipt", type=Path, required=True)
    parser.add_argument("--restoration-receipt", type=Path, required=True)
    parser.add_argument("--run-order", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.preregistration, args.installation_receipt,
                        args.restoration_receipt, args.run_order)
    except Exception as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
