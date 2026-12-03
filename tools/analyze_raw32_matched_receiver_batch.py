#!/usr/bin/env python3
"""Analyze the fixed A/C matched RAW32 sentinel schedule without signal decoding."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_raw32 import summarize_raw32_capture  # noqa: E402


SCHEDULE = ["A", "C", "C", "A", "A", "C"]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def analyze(preregistration: Path, run_order_path: Path) -> dict[str, Any]:
    plan = _load(preregistration)
    run_order = _load(run_order_path)
    if plan.get("schema") != "sdr8266-raw32-matched-receiver-preregistration/1":
        raise ValueError("unsupported RAW32 preregistration")
    if (run_order.get("schema") != "sdr8266-raw32-matched-receiver-run-order/1" or
            run_order.get("result") != "PASS"):
        raise ValueError("RAW32 run-order gate did not pass")
    if run_order.get("preregistration_sha256") != _hash(preregistration):
        raise ValueError("run-order receipt references a different preregistration")
    if run_order.get("raw32_map_receipt_sha256") != plan.get("raw32_map_receipt", {}).get("sha256"):
        raise ValueError("run-order linked memory-map receipt differs from preregistration")
    map_receipt = ROOT / plan.get("raw32_map_receipt", {}).get("file", "")
    if (not map_receipt.is_file() or _hash(map_receipt) !=
            plan.get("raw32_map_receipt", {}).get("sha256") or
            _load(map_receipt).get("result") != "PASS"):
        raise ValueError("RAW32 linked memory-map receipt failed hash/result validation")
    install_ref = Path(run_order.get("installation_receipt_file", ""))
    install_path = install_ref if install_ref.is_absolute() else ROOT / install_ref
    if (not install_path.is_file() or _hash(install_path) !=
            run_order.get("installation_receipt_sha256")):
        raise ValueError("run-order installation receipt is missing or hash-mismatched")
    installation = _load(install_path)
    expected_ports = {
        "A": plan.get("receivers", {}).get("A", {}).get("port_at_preflight"),
        "B": plan.get("source_profile", {}).get("port_at_preflight"),
        "C": plan.get("receivers", {}).get("C", {}).get("port_at_preflight"),
    }
    expected_identities = {
        "A": plan.get("receivers", {}).get("A", {}).get("usb_identity_sha256"),
        "B": plan.get("source_profile", {}).get("usb_identity_sha256"),
        "C": plan.get("receivers", {}).get("C", {}).get("usb_identity_sha256"),
    }
    if (any(not isinstance(value, str) or len(value) != 64
            for value in expected_identities.values()) or
            len(set(expected_identities.values())) != 3 or
            run_order.get("usb_identity_sha256_by_alias") != expected_identities):
        raise ValueError("preregistration USB hardware identity fingerprints are incomplete")
    if (installation.get("schema") != "sdr8266-raw32-matched-receiver-installation/1" or
            installation.get("result") != "PASS" or
            installation.get("preregistration_sha256") != _hash(preregistration) or
            installation.get("ports") != expected_ports or
            installation.get("usb_identity_sha256_by_alias") != expected_identities or
            installation.get("installation_order") != ["A", "C"] or
            installation.get("identity_chain_passed") is not True):
        raise ValueError("ordered RAW32 receiver installation identity chain did not pass")
    expected = [item.get("receiver") for item in plan.get("balanced_schedule", [])]
    if expected != SCHEDULE or run_order.get("completed_schedule") != SCHEDULE:
        raise ValueError("complete balanced A/C receiver schedule is required")
    if len(run_order.get("captures", [])) != len(SCHEDULE):
        raise ValueError("run-order capture list is incomplete")
    if run_order.get("all_devices_radio_off_verified") is not True:
        raise ValueError("run-order final safe-off checks did not pass")
    profile = plan.get("receiver_profile_during_run", {})
    if (profile.get("version") != "0.1.7" or profile.get("cpu_mhz") != 80 or
            profile.get("serial_baud") != 115200 or profile.get("channel") != 1 or
            profile.get("sample_count") != 2048 or
            profile.get("receiver_pll_offset_units") != 0):
        raise ValueError("preregistered receiver settings differ from the fixed RAW32 screen")
    receivers = plan.get("receivers", {})
    source_port = plan.get("source_profile", {}).get("port_at_preflight")

    rows = []
    run_dir = run_order_path.parent
    for sequence, (entry, alias) in enumerate(zip(run_order["captures"], SCHEDULE), start=1):
        expected_port = receivers.get(alias, {}).get("port_at_preflight")
        if (entry.get("sequence") != sequence or entry.get("receiver_alias") != alias or
                entry.get("receiver_port_at_preflight") != expected_port or
                entry.get("receiver_usb_identity_sha256") != expected_identities[alias] or
                entry.get("source_alias") != "B" or
                entry.get("source_port_at_preflight") != source_port or
                entry.get("source_usb_identity_sha256") != expected_identities["B"] or
                entry.get("channel") != profile["channel"] or
                entry.get("sample_count") != profile["sample_count"] or
                entry.get("baud") != profile["serial_baud"] or
                entry.get("capture_encoding") != "raw32"):
            raise ValueError("run-order entry differs from the preregistered schedule")
        payload = run_dir / entry["payload_file"]
        sidecar = run_dir / entry["capture_receipt_file"]
        if (_hash(payload) != entry.get("payload_sha256") or
                _hash(sidecar) != entry.get("capture_receipt_sha256")):
            raise ValueError("run-order capture payload/receipt hash mismatch")
        sidecar_receipt = _load(sidecar)
        if (sidecar_receipt.get("capture_port") != expected_port or
                sidecar_receipt.get("capture_port_usb_identity_sha256") != expected_identities[alias] or
                sidecar_receipt.get("source_port_usb_identity_sha256") != expected_identities["B"] or
                sidecar_receipt.get("channel") != profile["channel"] or
                sidecar_receipt.get("sample_count") != profile["sample_count"] or
                sidecar_receipt.get("serial_baud") != profile["serial_baud"] or
                sidecar_receipt.get("capture_sequence") != entry.get("capture_sequence")):
            raise ValueError("capture receipt identity/settings differ from preregistered receiver")
        if (sidecar_receipt.get("payload_sha256", "").upper() != _hash(payload) or
                sidecar_receipt.get("payload_bytes") != payload.stat().st_size):
            raise ValueError("capture receipt payload hash/length differs from payload bytes")
        device = sidecar_receipt.get("device", {})
        if (device.get("chip") != "ESP8266EX" or device.get("flash_bytes") != 4_194_304 or
                device.get("cpu_mhz") != profile["cpu_mhz"] or
                device.get("capture_map_safe") is not True):
            raise ValueError("capture receipt device/map identity differs from RAW32 screen")
        row = summarize_raw32_capture(payload)
        if row["source_gate_and_stop_verified"] is not True:
            raise ValueError("capture source gate/start/stop verification did not pass")
        row["schedule_sequence"] = sequence
        row["receiver_alias"] = alias
        row["receiver_port_at_preflight"] = expected_port
        row["receiver_usb_identity_sha256"] = expected_identities[alias]
        row["pair_index"] = (sequence + 1) // 2
        rows.append(row)

    per_receiver = {}
    for alias in ("A", "C"):
        captures = [row for row in rows if row["receiver_alias"] == alias]
        fractions = [row["upper_word_bits"]["sentinel_match_fraction"] for row in captures]
        per_receiver[alias] = {
            "capture_count": len(captures),
            "sentinel_match_fraction_by_capture": fractions,
            "capture_level_median": statistics.median(fractions),
            "capture_level_min": min(fractions),
            "capture_level_max": max(fractions),
        }
    return {
        "schema": "sdr8266-raw32-matched-receiver-analysis/1",
        "mission": "SDR8266-RX-001",
        "result": "PASS",
        "scientific_disposition": "DESCRIPTIVE_ONLY",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_sha256": _hash(preregistration),
        "run_order_sha256": _hash(run_order_path),
        "capture_count": len(rows),
        "replicate_unit": "capture; words within a capture are not independent replicates",
        "per_receiver_capture_level_summary": per_receiver,
        "captures": rows,
        "threshold_applied": False,
        "interpretation_limit": plan["interpretation_boundary"],
        "source_attribution": "NOT-ASSESSED",
        "calibrated_rf_or_sample_clock_claim": "NONE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preregistration", type=Path, required=True)
    parser.add_argument("--run-order", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = analyze(args.preregistration, args.run_order)
    except Exception as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
