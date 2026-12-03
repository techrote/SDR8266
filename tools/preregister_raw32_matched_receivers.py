#!/usr/bin/env python3
"""Freeze the balanced two-receiver RAW32 upper-word sentinel screen."""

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


IMPLEMENTATION_FILES = (
    ".github/workflows/qualification.yml",
    "python/sdr8266/rawburst.py",
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst_raw32.py",
    "python/sdr8266/rawburst_replay.py",
    "python/sdr8266/rxwire.py",
    "python/sdr8266/serialbench.py",
    "python/sdr8266/txcontrol.py",
    "specimens/rawburst/platformio.ini",
    "specimens/rawburst/src/main.cpp",
    "tests/test_rawburst.py",
    "tests/test_rawburst_capture.py",
    "tests/test_raw32_install_restore.py",
    "tests/test_rawburst_raw32.py",
    "tests/test_rawburst_replay.py",
    "tools/analyze_raw32_matched_receiver_batch.py",
    "tools/analyze_raw32_sentinel.py",
    "tools/capture_rawburst.py",
    "tools/firmware_receipts.py",
    "tools/install_raw32_matched_receivers.py",
    "tools/preregister_raw32_matched_receivers.py",
    "tools/run_raw32_matched_receiver_batch.py",
    "tools/restore_raw32_matched_receivers.py",
    "tools/verify_raw32_matched_receiver_batch.py",
    "tools/verify_raw32_restoration.py",
    "tools/prepare_raw32_preflight.py",
)

SCHEDULE = ["A", "C", "C", "A", "A", "C"]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read_json(relative: str) -> tuple[dict[str, Any], str]:
    path = ROOT / relative
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{relative} must contain a JSON object")
    return value, _hash(path)


def freeze(output: Path, preflight_dir: Path) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite preregistration: {output}")

    preflight_paths = {
        "A": preflight_dir / "board-a.json",
        "B": preflight_dir / "board-b.json",
        "C": preflight_dir / "board-c.json",
    }
    profiles = {}
    host_serial = {}
    preflight_hashes = {}
    preflight_objects = {}
    for alias, path in preflight_paths.items():
        try:
            relative = path.resolve().relative_to(ROOT).as_posix()
        except ValueError as exc:
            raise ValueError("preflight receipts must be inside the repository") from exc
        receipt, receipt_hash = _read_json(relative)
        preflight_hashes[alias] = {"file": relative, "sha256": receipt_hash}
        preflight_objects[alias] = receipt
        if receipt.get("result") != "PASS":
            raise ValueError(f"Board {alias} preflight did not pass")
        if receipt.get("device_alias") != f"Board {alias}":
            raise ValueError(f"preflight receipt alias does not match Board {alias}")
        if not isinstance(receipt.get("port"), str) or not receipt["port"].strip():
            raise ValueError(f"Board {alias} preflight must bind an explicit port")
        if (receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False):
            raise ValueError(f"Board {alias} preflight must be status-only")
        firmware = receipt.get("firmware")
        if not isinstance(firmware, dict):
            raise ValueError(f"Board {alias} preflight has no firmware identity")
        profiles[alias] = firmware
        host_serial[alias] = receipt.get("host_serial", {})
        profiles[alias]["_preflight_port"] = receipt["port"]
        fingerprint = receipt.get("usb_identity_sha256")
        if not isinstance(fingerprint, str) or len(fingerprint) != 64:
            raise ValueError(f"Board {alias} preflight does not freeze a USB hardware identity")
        profiles[alias]["_preflight_usb_identity_sha256"] = fingerprint
        if (receipt.get("preflight_safe_off", {}).get("result") != "PASS" or
                receipt.get("radio_off_verified_at_collection_end") is not True):
            raise ValueError(f"Board {alias} preflight did not close with verified radio-off")

    if len({profiles[alias]["_preflight_port"].casefold() for alias in "ABC"}) != 3:
        raise ValueError("each board must have a distinct frozen serial port")
    if len({profiles[alias]["_preflight_usb_identity_sha256"] for alias in "ABC"}) != 3:
        raise ValueError("each board must have a distinct frozen USB hardware identity")

    if (profiles["A"].get("version") != "0.1.3" or
            profiles["A"].get("cpu_mhz") != 80 or
            profiles["A"].get("firmware") != "sdr8266-rawburst" or
            profiles["A"].get("chip") != "ESP8266EX" or
            profiles["A"].get("flash_bytes") != 4_194_304 or
            profiles["A"].get("channel") != 0 or
            profiles["A"].get("rx_pll_offset_units") != 0 or
            profiles["A"].get("map_safe") is not True or
            host_serial["A"].get("baud") != 115200 or
            profiles["A"].get("radio") != "off"):
        raise ValueError("Board A preflight does not match rawburst 0.1.3 / 80 MHz / 115200 / off")
    if (profiles["C"].get("version") != "0.1.5" or
            profiles["C"].get("cpu_mhz") != 160 or
            profiles["C"].get("firmware") != "sdr8266-rawburst" or
            profiles["C"].get("chip") != "ESP8266EX" or
            profiles["C"].get("flash_bytes") != 4_194_304 or
            profiles["C"].get("channel") != 0 or
            profiles["C"].get("rx_pll_offset_units") != 0 or
            profiles["C"].get("map_safe") is not True or
            host_serial["C"].get("baud") != 460800 or
            profiles["C"].get("radio") != "off"):
        raise ValueError("Board C preflight does not match rawburst 0.1.5 / 160 MHz / 460800 / off")
    if (profiles["B"].get("version") != "0.1.18" or
            profiles["B"].get("firmware") != "sdr8266-tx-fixed-2412" or
            host_serial["B"].get("baud") != 115200 or
            preflight_objects["B"].get("action") != "status" or
            preflight_objects["B"].get("radio_off_verified") is not True or
            preflight_objects["B"].get("shutdown_checks_passed") is not True or
            profiles["B"].get("chip") != "ESP8266EX" or
            profiles["B"].get("flash_bytes") != 4_194_304 or
            profiles["B"].get("channel") != 0 or
            profiles["B"].get("tx_pll_offset_units") != 0 or
            profiles["B"].get("center_mhz") != 0 or
            profiles["B"].get("radio") != "off" or
            profiles["B"].get("shutdown_checks_passed") is not True or
            profiles["B"].get("tone_gate_off_readback") is not True or
            profiles["B"].get("tx_clock_readback") is not False or
            profiles["B"].get("wifi_off_readback") is not True or
            "rawburst-window" not in str(profiles["B"].get("capabilities", "")).split(",")):
        raise ValueError("Board B preflight does not match the radio-off TX 0.1.18 profile")

    artifacts = {}
    artifact_specs = {
        "raw32_target": (
            "evidence/build/rx-rawburst-raw32-0.1.7.json",
            "dist/rawburst-0.1.7/sdr8266-rx-rawburst-raw32-0.1.7.bin"),
        "restore_A": (
            "evidence/build/rx-rawburst-0.1.3.json",
            "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin"),
        "restore_C": (
            "evidence/build/rx-rawburst-460800-0.1.5.json",
            "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin"),
    }
    map_path = "evidence/build/rawburst-memory-map-0.1.7-raw32.json"
    map_receipt, map_hash = _read_json(map_path)
    if map_receipt.get("result") != "PASS":
        raise ValueError("RAW32 target linked map did not pass")
    for name, (receipt_path, image_path) in artifact_specs.items():
        receipt, receipt_hash = _read_json(receipt_path)
        image = ROOT / image_path
        image_hash = _hash(image)
        if (receipt.get("result") != "PASS" or receipt.get("sha256") != image_hash or
                receipt.get("image_header_and_checksum") != "PASS"):
            raise ValueError(f"firmware artifact receipt does not match {image_path}")
        artifacts[name] = {
            "receipt_file": receipt_path,
            "receipt_sha256": receipt_hash,
            "image_file": image_path,
            "image_sha256": image_hash,
            "image_bytes": image.stat().st_size,
            "settings": receipt.get("settings"),
        }

    file_hashes = {
        relative: _hash(ROOT / relative)
        for relative in IMPLEMENTATION_FILES
    }
    plan = {
        "schema": "sdr8266-raw32-matched-receiver-preregistration/1",
        "mission": "SDR8266-RX-001",
        "result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scientific_question": (
            "Under one identical 80 MHz / 115200 rawburst 0.1.7 receiver profile, "
            "what fraction of each captured word's upper 12 bits matches the known "
            "pre-capture upper-bit sentinel 0x5AA on Board A and Board C?"
        ),
        "interpretation_boundary": (
            "Bits 20..31 are transported verbatim and described as opaque. A sentinel "
            "match or mismatch is not evidence of ADC width, a 32-bit I/Q format, "
            "calibrated RF amplitude/frequency, or source association."
        ),
        "receiver_profile_during_run": {
            "firmware": "sdr8266-rawburst",
            "version": "0.1.7",
            "raw32_capable": True,
            "cpu_mhz": 80,
            "serial_baud": 115200,
            "serial_format": "8N1",
            "channel": 1,
            "sample_count": 2048,
            "receiver_pll_offset_units": 0,
            "sample_rate_hz_user_supplied": 40000000,
            "sample_rate_is_physical_measurement": False,
        },
        "source_profile": {
            "board_alias": "B",
            "port_at_preflight": profiles["B"]["_preflight_port"],
            "usb_identity_sha256": profiles["B"]["_preflight_usb_identity_sha256"],
            "serial_baud_at_preflight": host_serial["B"].get("baud", 115200),
            "firmware": "sdr8266-tx-fixed-2412",
            "version": "0.1.18",
            "event": "one explicit fixed channel-1 / 2412 MHz RAWBURST_WINDOW 30 ms pulse per capture",
            "hard_gate_deadline_ms": 100,
            "start_disabled": True,
            "source_start_command_requires_host_action": True,
        },
        "receivers": {
            "A": {"port_at_preflight": profiles["A"]["_preflight_port"],
                  "usb_identity_sha256": profiles["A"]["_preflight_usb_identity_sha256"],
                  "serial_baud_at_preflight": host_serial["A"]["baud"],
                  "preflight_profile": {k: v for k, v in profiles["A"].items()
                                        if not k.startswith("_preflight_")}},
            "C": {"port_at_preflight": profiles["C"]["_preflight_port"],
                  "usb_identity_sha256": profiles["C"]["_preflight_usb_identity_sha256"],
                  "serial_baud_at_preflight": host_serial["C"]["baud"],
                  "preflight_profile": {k: v for k, v in profiles["C"].items()
                                        if not k.startswith("_preflight_")}},
        },
        "balanced_schedule": [
            {"sequence": index, "receiver": receiver, "source_mode": "bounded-active"}
            for index, receiver in enumerate(SCHEDULE, start=1)
        ],
        "controls": {
            "order_balance": "A-C / C-A / A-C across three sequential pairs",
            "source_off_sham": False,
            "hardware_identity": (
                "Each alias is frozen to a SHA-256 fingerprint of the CH340 hardware ID; "
                "the explicit port and fingerprint are rechecked before every device operation. "
                "Any port remap or fingerprint change aborts the session before the next operation."
            ),
            "rationale": (
                "This batch tests RAW32 transport and upper-word sentinel behavior, not RF source association. "
                "No signal decoding or source-on/off comparison will be performed."
            ),
            "pre_capture_sentinel_upper12": "0x5AA",
        },
        "fixed_analysis": {
            "metrics": [
                "per-capture fraction of words whose upper 12 bits equal 0x5AA",
                "per-capture upper-12 value histogram",
                "per-bit set counts for word bits 20..31",
            ],
            "threshold_applied": False,
            "replicate_unit": "capture; individual sample words are not independent replicates",
            "aggregate": "report each receiver's three capture values and descriptive median/min/max only",
            "disposition": "DESCRIPTIVE_ONLY; no source-attribution or calibrated interpretation",
        },
        "stop_criteria": [
            "stop if a selected port no longer matches its frozen CH340 hardware identity",
            "stop if USB enumeration changes; reidentify all board aliases before any retry",
            "stop immediately on a receiver/source firmware identity or radio-off mismatch",
            "stop on any RAW32 header/count/CRC/trailer/sequence/guard/outside-buffer failure",
            "stop if the source gate is not active at the admission readback",
            "stop if bounded source stop or any shutdown/off check fails",
            "do not continue after a failed run entry; preserve partial evidence and restore both receivers",
        ],
        "restoration": {
            "A": artifacts["restore_A"],
            "C": artifacts["restore_C"],
            "B": {"action": "status-only; TX 0.1.18 remains installed, centered, stopped and radio off"},
            "verification": "write-verify each receiver restoration image, then read-only firmware/off profile checks",
        },
        "preflight_receipts": preflight_hashes,
        "artifacts": artifacts,
        "raw32_map_receipt": {"file": map_path, "sha256": map_hash},
        "implementation_file_sha256": file_hashes,
        "analysis_artifact": (
            "evidence/physical/esp8266-raw32-matched-receivers-20261130/analysis.json"
        ),
        "scope": (
            "A bounded controlled-source acquisition/transport diagnostic on two matched receivers. "
            "It does not measure or decode third-party communications and does not calibrate RF or sample time."
        ),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8", newline="\n")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="write a new preregistration; existing files are never overwritten")
    parser.add_argument("--preflight-dir", type=Path, required=True,
                        help="fresh status-only board-a.json/board-b.json/board-c.json receipts")
    args = parser.parse_args()
    plan = freeze(args.output, args.preflight_dir)
    print(json.dumps(plan, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
