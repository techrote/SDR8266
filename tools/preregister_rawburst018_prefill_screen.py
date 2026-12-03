#!/usr/bin/env python3
"""Freeze the balanced 32-capture RAW32 prefill/source-state screen."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from sdr8266.rawburst018_analysis import REQUIRED_IMPLEMENTATION_FILES  # noqa: E402

DEFAULT_PREFLIGHT = ROOT / "evidence" / "physical" / "rawburst-0.1.8-prefill-screen-20261130" / "preflight-current"
DEFAULT_OUTPUT = ROOT / "evidence" / "physical" / "rawburst-0.1.8-prefill-screen-20261130" / "preregistration.json"
PREFILL_VALUES = {"0x5AA": 0x5AA, "0xA55": 0xA55}
RANDOM_SEED = 0x1826C

IMPLEMENTATION_FILES = tuple(sorted(REQUIRED_IMPLEMENTATION_FILES))

PATTERN_GATE = {
    "pass_min_block_score": 0.90,
    "no_follow_max_abs_block_score": 0.10,
    "blocks_required_per_receiver_source_cell": 4,
    "cell_pass_rule": "all_block_scores_at_or_above_pass_min",
    "cell_fail_rule": "all_absolute_block_scores_at_or_below_no_follow_max_abs",
    "otherwise": "INCONCLUSIVE",
    "overall_pass_rule": "all_four_receiver_source_cells_pass",
    "overall_fail_rule": "all_four_receiver_source_cells_fail",
}


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    canonical = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest().upper()


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read_json(path: Path) -> tuple[dict[str, Any], str]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value, _hash(path)


def _load_preflight(preflight_dir: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    collection_path = preflight_dir / "collection.json"
    collection, collection_hash = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("failures") or collection.get("safe_off_failures") or
            collection.get("safe_off_interruptions")):
        raise ValueError("preflight collection did not pass every identity/profile/safe-off gate")

    receipts: dict[str, Any] = {}
    objects: dict[str, Any] = {}
    for alias, filename in (("A", "board-a.json"), ("B", "board-b.json"), ("C", "board-c.json")):
        path = preflight_dir / filename
        receipt, digest = _read_json(path)
        if (receipt.get("result") != "PASS" or
                receipt.get("claim_class") != "PHYSICAL-STATUS-ONLY" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                receipt.get("radio_off_verified_at_collection_end") is not True or
                receipt.get("preflight_safe_off", {}).get("result") != "PASS" or
                receipt.get("preflight_safe_off", {}).get("radio_off_verified") is not True):
            raise ValueError(f"Board {alias} receipt is not a status-only, safe-off preflight")
        port = receipt.get("port")
        identity = receipt.get("usb_identity_sha256")
        if (not isinstance(port, str) or not port or not isinstance(identity, str) or
                len(identity) != 64):
            raise ValueError(f"Board {alias} preflight lacks a port or USB identity fingerprint")
        receipts[alias] = {"file": _relative(path), "sha256": digest}
        objects[alias] = receipt

    ports = {alias: objects[alias]["port"] for alias in "ABC"}
    identities = {alias: objects[alias]["usb_identity_sha256"] for alias in "ABC"}
    if (len({port.casefold() for port in ports.values()}) != 3 or
            len(set(identities.values())) != 3):
        raise ValueError("preflight must bind three distinct explicit ports and CH340 identities")
    selected = collection.get("selected_ports", {})
    if selected != ports:
        raise ValueError("collection-selected A/B/C ports differ from the individual receipts")
    enumerated = collection.get("enumerated_ch340_ports", [])
    if not isinstance(enumerated, list) or not set(ports.values()).issubset(enumerated):
        raise ValueError("preflight enumeration does not contain all three selected ESP8266 ports")
    # COM28 was present but not assigned or opened. Preserve that fact explicitly.
    unassigned = sorted(set(enumerated) - set(ports.values()))

    created = datetime.fromisoformat(str(collection.get("created_utc")))
    if created.tzinfo is None:
        raise ValueError("preflight collection timestamp lacks a timezone")
    age = datetime.now(timezone.utc) - created.astimezone(timezone.utc)
    if age < timedelta(seconds=-30) or age > timedelta(hours=2):
        raise ValueError("preflight collection must be no more than two hours old at preregistration")

    profiles = {alias: objects[alias]["firmware"] for alias in "ABC"}
    serial = {alias: objects[alias].get("host_serial", {}).get("baud") for alias in "ABC"}
    a, b, c = profiles["A"], profiles["B"], profiles["C"]
    if (a.get("firmware") != "sdr8266-rawburst" or a.get("version") != "0.1.3" or
            a.get("chip") != "ESP8266EX" or a.get("flash_bytes") != 4_194_304 or
            a.get("cpu_mhz") != 80 or a.get("map_safe") is not True or
            a.get("channel") != 0 or a.get("rx_pll_offset_units") != 0 or
            a.get("radio") != "off" or serial["A"] != 115200):
        raise ValueError("Board A preflight must be rawburst 0.1.3 / 80 MHz / 115200 / centered / off")
    if (c.get("firmware") != "sdr8266-rawburst" or c.get("version") != "0.1.5" or
            c.get("chip") != "ESP8266EX" or c.get("flash_bytes") != 4_194_304 or
            c.get("cpu_mhz") != 160 or c.get("map_safe") is not True or
            c.get("channel") != 0 or c.get("rx_pll_offset_units") != 0 or
            c.get("radio") != "off" or serial["C"] != 460800):
        raise ValueError("Board C preflight must be rawburst 0.1.5 / 160 MHz / 460800 / centered / off")
    if (b.get("firmware") != "sdr8266-tx-fixed-2412" or b.get("version") != "0.1.18" or
            b.get("chip") != "ESP8266EX" or b.get("flash_bytes") != 4_194_304 or
            b.get("cpu_mhz") != 80 or b.get("radio") != "off" or
            b.get("channel") != 0 or b.get("tx_pll_offset_units") != 0 or
            b.get("center_mhz") != 0 or b.get("shutdown_checks_passed") is not True or
            b.get("tone_gate_off_readback") is not True or b.get("tx_clock_readback") is not False or
            b.get("wifi_off_readback") is not True or serial["B"] != 115200 or
            objects["B"].get("action") != "status"):
        raise ValueError("Board B preflight must be stopped TX 0.1.18 / 80 MHz / 115200 / centered / off")
    for alias in "ABC":
        nested = objects[alias].get("preflight_safe_off", {}).get("usb_identity_sha256")
        if nested != identities[alias]:
            raise ValueError(f"Board {alias} safe-off receipt identity differs from its preflight identity")
    return collection, objects, receipts, {"ports": ports, "identities": identities,
                                           "unassigned_ports": unassigned}, {
        "collection": {"file": _relative(collection_path), "sha256": collection_hash},
    }


def _artifact(name: str, receipt_name: str, image_name: str) -> dict[str, Any]:
    receipt_path = ROOT / receipt_name
    image_path = ROOT / image_name
    receipt, receipt_hash = _read_json(receipt_path)
    image_hash = _hash(image_path)
    if (receipt.get("result") != "PASS" or
            receipt.get("image_header_and_checksum") != "PASS" or
            receipt.get("sha256") != image_hash or
            receipt.get("bytes") != image_path.stat().st_size):
        raise ValueError(f"build receipt {receipt_name} does not validate {image_name}")
    if name == "rawburst018_target":
        if (receipt.get("schema") != "sdr8266-rawburst018-build-receipt/1" or
                receipt.get("settings", {}).get("runtime_serial_baud") != "115200" or
                receipt.get("settings", {}).get("cpu_hz") != "80000000L"):
            raise ValueError("target build receipt does not bind the pinned 0.1.8 profile")
    return {
        "image_file": image_name,
        "image_sha256": image_hash,
        "image_bytes": image_path.stat().st_size,
        "receipt_file": receipt_name,
        "receipt_sha256": receipt_hash,
        "settings": receipt.get("settings"),
    }


def _schedule() -> list[dict[str, Any]]:
    rng = random.Random(RANDOM_SEED)
    rows: list[dict[str, Any]] = []
    sequence = 1
    receiver_index = {"A": 0, "C": 1}
    prefill_index = {"0x5AA": 0, "0xA55": 1}
    for block in range(1, 5):
        cells = [(alias, prefill) for alias in ("A", "C") for prefill in PREFILL_VALUES]
        rng.shuffle(cells)
        for alias, prefill in cells:
            pair_id = f"B{block}-{alias}-{prefill}"
            order = ("on-first" if (block - 1 + receiver_index[alias] +
                                    prefill_index[prefill]) % 2 else "off-first")
            modes = (("bounded-active", "source-off") if order == "on-first" else
                     ("source-off", "bounded-active"))
            for mode in modes:
                rows.append({
                    "sequence": sequence,
                    "block": block,
                    "receiver_alias": alias,
                    "prefill": prefill,
                    "source_mode": mode,
                    "pair_id": pair_id,
                    "pair_order": order,
                })
                sequence += 1
    return rows


def freeze(output: Path, preflight_dir: Path) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite preregistration: {output}")
    output.resolve().relative_to(ROOT.resolve())
    preflight_dir.resolve().relative_to(ROOT.resolve())
    collection, objects, preflight_hashes, device_map, collection_ref = _load_preflight(preflight_dir)

    target = _artifact(
        "rawburst018_target",
        "evidence/build/rx-rawburst-raw32-prefill-0.1.8.json",
        "dist/rawburst-0.1.8-prefill/sdr8266-rx-rawburst-raw32-prefill-0.1.8.bin")
    restore_a = _artifact(
        "restore_A", "evidence/build/rx-rawburst-0.1.3.json",
        "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin")
    restore_c = _artifact(
        "restore_C", "evidence/build/rx-rawburst-460800-0.1.5.json",
        "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin")
    map_path = ROOT / "evidence" / "build" / "rawburst-memory-map-0.1.8-raw32.json"
    map_receipt, map_hash = _read_json(map_path)
    target_receipt, _ = _read_json(ROOT / target["receipt_file"])
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != target_receipt.get("elf_sha256")):
        raise ValueError("linked-map receipt does not PASS for the preregistered target ELF")

    source = objects["B"]["firmware"]
    receivers = {}
    for alias in ("A", "C"):
        receipt = objects[alias]
        receivers[alias] = {
            "port_at_preflight": receipt["port"],
            "usb_identity_sha256": receipt["usb_identity_sha256"],
            "serial_baud_at_preflight": receipt["host_serial"]["baud"],
            "preflight_profile": receipt["firmware"],
        }
    implementation_hashes = {}
    for relative in IMPLEMENTATION_FILES:
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"required implementation source is missing: {relative}")
        implementation_hashes[relative] = _source_hash(path)

    plan: dict[str, Any] = {
        "schema": "sdr8266-rawburst018-prefill-preregistration/1",
        "mission": "SDR8266-RX-001",
        "result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scientific_question": (
            "When the complete 2048-word capture buffer is prefilled with either of two complementary "
            "12-bit patterns and verified before acquisition, do the opaque captured upper-12-bit "
            "values follow the selected prefill consistently across two ESP8266 receivers, and does "
            "the descriptive distribution change between a bounded owned-source event and a source-off sham?"),
        "interpretation_boundary": (
            "This tests capture-buffer prefill dependence and descriptive on/off distribution differences. "
            "It does not identify the native RF sample format, ADC width, I/Q layout, calibrated sample rate, "
            "RF frequency/amplitude, sensitivity, bandwidth, or source attribution."),
        "device_scope": {
            "boards": "A/B/C are the three identified ESP8266EX / 4 MiB boards; no Pico, ESP8285, or S3 operation",
            "ports_are_locators": True,
            "unassigned_enumerated_ports": device_map["unassigned_ports"],
            "unassigned_ports_opened": False,
        },
        "receiver_profiles_before_install": {
            "A": {"version": "0.1.3", "cpu_mhz": 80, "baud": 115200,
                  "channel": 0, "rx_pll_offset_units": 0, "radio": "off"},
            "C": {"version": "0.1.5", "cpu_mhz": 160, "baud": 460800,
                  "channel": 0, "rx_pll_offset_units": 0, "radio": "off"},
        },
        "receiver_profile_during_run": {
            "firmware": "sdr8266-rawburst", "version": "0.1.8",
            "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
            "channel": 1, "sample_count": 2048,
            "sample_rate_hz_user_supplied": 40000000,
            "sample_rate_is_physical_measurement": False,
            "raw32_encoding": "raw32-le-u32", "receiver_pll_offset_units": 0,
            "source_pll_offset_units": 0, "timeout_s": 10.0,
            "radio_off_after_each_finite_capture": True,
        },
        "source_profile": {
            "board_alias": "B", "port_at_preflight": device_map["ports"]["B"],
            "usb_identity_sha256": device_map["identities"]["B"],
            "serial_baud_at_preflight": objects["B"]["host_serial"]["baud"],
            "firmware": source["firmware"], "version": source["version"],
            "cpu_mhz": source["cpu_mhz"], "chip": source["chip"],
            "channel_at_preflight": source["channel"], "center_mhz_at_preflight": source["center_mhz"],
            "tx_pll_offset_units_at_preflight": source["tx_pll_offset_units"],
            "bounded_event": "one explicit TX 0.1.18 RAWBURST_WINDOW at fixed channel 1 / requested 2412 MHz for 30 ms",
            "max_bounded_active_events": 16,
            "start_disabled": True,
            "source_off_controls_open_source_port": False,
            "absolute_rf_output_calibrated": False,
        },
        "receivers": receivers,
        "randomization": {
            "seed": RANDOM_SEED,
            "method": "deterministic pseudorandom shuffle of the four receiver × prefill cells within each block; pair members stay adjacent",
            "pair_order_counterbalance": "within each block, two cells are on-first and two are off-first; each cell alternates order across blocks",
            "schedule_rows": 32,
        },
        "schedule": _schedule(),
        "controls": {
            "blocks": 4,
            "factorial_cells_per_block": "Board A/C × prefill 0x5AA/0xA55 × source-off/bounded-active",
            "matched_pairs": 16,
            "pairing": "same board, selected prefill, and block; source-off and one bounded active capture adjacent",
            "source_off_control": "Board B status-checked radio-off before and after; source port is not opened by capture adapter",
            "source_active_control": "Board B is status-checked off before explicit start; receiver gate-readback is checked; bounded stop/shutdown is checked after capture",
            "board_order": "both receiver devices participate in each block; block order randomized and within-cell pair order counterbalanced",
        },
        "fixed_analysis": {
            "pattern_follow_score": (
                "For each 32-bit word, compare bits 20..31 with the requested 12-bit prefill and its complement; "
                "per-capture score is requested-pattern bit agreement fraction minus complement bit agreement fraction, "
                "averaged across all samples and 12 upper bits, giving [-1,+1]. For each block × receiver × source state, "
                "average the two scores from the complementary-prefill captures."),
            "pattern_follow_gate": PATTERN_GATE,
            "source_state_comparison": {
                "metric": "total variation distance between each adjacent source-off and bounded-active upper-12 histogram",
                "inference_threshold": None,
                "disposition": "DESCRIPTIVE_ONLY; does not qualify source association or source attribution",
            },
            "replicate_unit": "capture; source-off/active comparisons are paired captures; words are within-capture observations",
            "calibration": "requested sample rate and carrier are uncalibrated; no absolute physical interpretation",
            "timing_counters": {
                "command_recognition_to_capture_start": (
                    "starts after complete RAW32 line reception and prefill-selector validation, before "
                    "sample-count parsing; retain as a positive uint32 firmware-operation diagnostic. "
                    "0.1.8 includes the full 2048-word prefill write/readback and arm setup, so the "
                    "prefill-free <80000-cycle legacy gate does not apply"),
                "capture_start_to_done": "retain as a separate positive uint32 hardware-path diagnostic",
                "disposition": "neither counter is an RF sample clock or a source-overlap measurement; neither changes the predeclared pattern-follow gate",
            },
        },
        "stop_criteria": [
            "stop before flashing if any A/B/C fingerprint, profile, preflight receipt, firmware artifact, linked map, or source hash does not match",
            "stop immediately on USB enumeration/identity change; preserve partial evidence and reidentify before any retry",
            "stop on any receiver identity/profile/channel/center/radio-off mismatch",
            "stop on missing/invalid RAW32 selector echo, pre-arm buffer readback, sequence-specific prefill CRC, frame/count/payload CRC, guard, unwritten-buffer, overrun, or post-capture radio-off gate",
            "stop if source status is not positively radio-off before a trial, the receiver gate readback is not active for an active event, or any TX stop/shutdown check fails",
            "stop on the first failed condition; do not replace a failed capture or continue the schedule",
            "always execute and record safe-off and exact A/C restoration, including after partial installation or a run failure",
        ],
        "restoration": {
            "A": restore_a,
            "C": restore_c,
            "B": "keep TX 0.1.18 installed; status/ESTOP and verify radio/gate off",
            "verification": "write/verify plus full flash readback SHA and fresh centered/off profile probes on A/C; final all-board safe-off probe",
        },
        "preflight_receipts": preflight_hashes,
        "preflight_collection_receipt": collection_ref["collection"],
        "artifacts": {
            "rawburst018_target": target,
            "restore_A": restore_a,
            "restore_C": restore_c,
        },
        "target_image_sha256": target["image_sha256"],
        "raw32_map_receipt": {"file": _relative(map_path), "sha256": map_hash},
        "implementation_file_sha256": implementation_hashes,
        "outputs": {
            "installation_receipt": "installation.json",
            "run_order": "run-order.json",
            "analysis": "analysis.json",
            "restoration_receipt": "restoration.json",
            "restoration_verification": "restoration-verification.json",
        },
        "scope": (
            "Finite controlled-source rawburst buffer-selection screen on two of the three owned ESP8266 boards. "
            "No third-party traffic is decoded; no continuous capture or calibrated RF claim is made."),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8", newline="\n")
    return plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, default=DEFAULT_PREFLIGHT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        plan = freeze(args.output, args.preflight_dir)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(plan, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
