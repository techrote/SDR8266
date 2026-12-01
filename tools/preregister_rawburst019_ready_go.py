#!/usr/bin/env python3
"""Freeze the 16-capture RAW32 0.1.9 READY/GO source-state replication."""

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

from sdr8266.rawburst019_analysis import (  # noqa: E402
    CONTROL_RMS_FLOOR_NORMALIZED, PRIMARY_RATIO_THRESHOLD,
    REQUIRED_IMPLEMENTATION_FILES,
)

BASELINE_PLAN = ROOT / "evidence/physical/rawburst-0.1.8-prefill-screen-20261130/preregistration-20261130T2237Z.json"
DEFAULT_PREFLIGHT = ROOT / "evidence/physical/rawburst-0.1.9-ready-go-20261201/preflight-20261201T0047Z"
DEFAULT_OUTPUT = ROOT / "evidence/physical/rawburst-0.1.9-ready-go-20261201/preregistration.json"
PREFILL = "0x5AA"
SEED = 0x199826


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _source_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest().upper()


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _load_preflight(directory: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    collection_path = directory / "collection.json"
    collection = _read_json(collection_path)
    if (collection.get("result") != "PASS" or
            collection.get("preflight_profiles_passed") is not True or
            collection.get("all_devices_radio_off_verified") is not True or
            collection.get("failures") or collection.get("safe_off_failures") or
            collection.get("safe_off_interruptions")):
        raise ValueError("fresh preflight must pass identity, profile and all-board safe-off gates")
    timestamp = datetime.fromisoformat(str(collection.get("created_utc")))
    if timestamp.tzinfo is None:
        raise ValueError("preflight timestamp must include its UTC offset")
    age = datetime.now(timezone.utc) - timestamp.astimezone(timezone.utc)
    if age < timedelta(seconds=-30) or age > timedelta(hours=2):
        raise ValueError("preflight must be no more than two hours old when the plan is frozen")

    ports = collection.get("selected_ports")
    identities = collection.get("usb_identity_sha256_by_alias")
    enumerated = collection.get("enumerated_ch340_ports")
    if (not isinstance(ports, dict) or set(ports) != set("ABC") or
            len({str(port).casefold() for port in ports.values()}) != 3 or
            not isinstance(identities, dict) or set(identities) != set("ABC") or
            len(set(identities.values())) != 3 or
            not isinstance(enumerated, list) or not set(ports.values()).issubset(enumerated)):
        raise ValueError("preflight does not bind three distinct selected CH340 bridges")

    receipts: dict[str, Any] = {}
    for alias in "ABC":
        path = directory / f"board-{alias.lower()}.json"
        receipt = _read_json(path)
        if (receipt.get("result") != "PASS" or
                receipt.get("claim_class") != "PHYSICAL-STATUS-ONLY" or
                receipt.get("device_alias") != f"Board {alias}" or
                receipt.get("port") != ports[alias] or
                receipt.get("usb_identity_sha256") != identities[alias] or
                receipt.get("capture_started") is not False or
                receipt.get("rf_stimulus_used") is not False or
                receipt.get("radio_off_verified_at_collection_end") is not True or
                receipt.get("preflight_safe_off", {}).get("result") != "PASS"):
            raise ValueError(f"Board {alias} preflight is not a hashable status-only safe-off receipt")
        receipts[alias] = {
            "file": _relative(path), "sha256": _hash(path), "receipt": receipt,
        }
    if ports != {alias: receipts[alias]["receipt"]["port"] for alias in "ABC"}:
        raise ValueError("collection selected ports differ from board receipts")
    if identities != {alias: receipts[alias]["receipt"]["usb_identity_sha256"] for alias in "ABC"}:
        raise ValueError("collection identities differ from board receipts")

    a, b, c = (receipts[alias]["receipt"] for alias in "ABC")
    a_info, b_info, c_info = a["firmware"], b["firmware"], c["firmware"]
    if (a_info.get("firmware") != "sdr8266-rawburst" or a_info.get("version") != "0.1.3" or
            a_info.get("chip") != "ESP8266EX" or a_info.get("flash_bytes") != 4_194_304 or
            a_info.get("cpu_mhz") != 80 or a_info.get("map_safe") is not True or
            a_info.get("radio") != "off" or a_info.get("channel") != 0 or
            a_info.get("rx_pll_offset_units") != 0 or a["host_serial"].get("baud") != 115200):
        raise ValueError("Board A must be identified at its centered/off rawburst 0.1.3 / 80 MHz / 115200 profile")
    if (c_info.get("firmware") != "sdr8266-rawburst" or c_info.get("version") != "0.1.5" or
            c_info.get("chip") != "ESP8266EX" or c_info.get("flash_bytes") != 4_194_304 or
            c_info.get("cpu_mhz") != 160 or c_info.get("map_safe") is not True or
            c_info.get("radio") != "off" or c_info.get("channel") != 0 or
            c_info.get("rx_pll_offset_units") != 0 or c["host_serial"].get("baud") != 460800):
        raise ValueError("Board C must be identified at its centered/off rawburst 0.1.5 / 160 MHz / 460800 profile")
    capabilities = set(str(b_info.get("capabilities", "")).split(","))
    if (b_info.get("firmware") != "sdr8266-tx-fixed-2412" or b_info.get("version") != "0.1.18" or
            b_info.get("chip") != "ESP8266EX" or b_info.get("flash_bytes") != 4_194_304 or
            b_info.get("cpu_mhz") != 80 or b_info.get("radio") != "off" or
            b_info.get("channel") != 0 or b_info.get("center_mhz") != 0 or
            b_info.get("tx_pll_offset_units") != 0 or
            b_info.get("tone_gate_off_readback") is not True or
            b_info.get("tx_clock_readback") is not False or
            b_info.get("wifi_off_readback") is not True or
            b_info.get("shutdown_checks_passed") is not True or
            "rawburst-window" not in capabilities or b["host_serial"].get("baud") != 115200):
        raise ValueError("Board B must be identified at its stopped/off TX 0.1.18 profile")
    return collection, receipts, {
        "ports": {str(key): str(value) for key, value in ports.items()},
        "identities": identities,
        "unassigned_enumerated_ports": sorted(set(enumerated) - set(ports.values())),
    }


def _artifact(image_relative: str, receipt_relative: str,
              expected_schema: str | None = None) -> dict[str, Any]:
    image_path, receipt_path = ROOT / image_relative, ROOT / receipt_relative
    receipt = _read_json(receipt_path)
    image_digest = _hash(image_path)
    if (receipt.get("result") != "PASS" or
            receipt.get("sha256") != image_digest or
            receipt.get("bytes") != image_path.stat().st_size or
            (expected_schema is not None and receipt.get("schema") != expected_schema)):
        raise ValueError(f"build receipt does not bind the exact image {image_relative}")
    return {
        "image_file": image_relative,
        "image_sha256": image_digest,
        "image_bytes": image_path.stat().st_size,
        "receipt_file": receipt_relative,
        "receipt_sha256": _hash(receipt_path),
    }


def _schedule() -> list[dict[str, Any]]:
    rng = random.Random(SEED)
    rows: list[dict[str, Any]] = []
    sequence = 1
    for block in range(1, 5):
        receivers = ["A", "C"]
        rng.shuffle(receivers)
        for alias in receivers:
            index = 0 if alias == "A" else 1
            order = "on-first" if (block + index) % 2 == 0 else "off-first"
            modes = (("bounded-active", "source-off") if order == "on-first" else
                     ("source-off", "bounded-active"))
            pair_id = f"{alias}-B{block}"
            for mode in modes:
                rows.append({
                    "sequence": sequence,
                    "block": block,
                    "receiver_alias": alias,
                    "prefill": PREFILL,
                    "source_mode": mode,
                    "pair_id": pair_id,
                    "pair_order": order,
                })
                sequence += 1
    return rows


def _validate_schedule(rows: list[dict[str, Any]]) -> None:
    if len(rows) != 16 or [row.get("sequence") for row in rows] != list(range(1, 17)):
        raise ValueError("schedule must contain exactly 16 sequential captures")
    pairs: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if (row.get("receiver_alias") not in {"A", "C"} or
                row.get("prefill") != PREFILL or
                row.get("source_mode") not in {"bounded-active", "source-off"}):
            raise ValueError("schedule contains an unsupported board, prefill or source state")
        pairs.setdefault(row["pair_id"], []).append(row)
    if len(pairs) != 8:
        raise ValueError("schedule must contain exactly eight adjacent source-state pairs")
    for pair_id, pair in pairs.items():
        if (len(pair) != 2 or
                {row["source_mode"] for row in pair} != {"bounded-active", "source-off"} or
                pair[1]["sequence"] != pair[0]["sequence"] + 1 or
                len({(row["receiver_alias"], row["prefill"], row["block"])
                     for row in pair}) != 1):
            raise ValueError(f"pair {pair_id} is not adjacent and matched")
        order = pair[0]["pair_order"]
        expected_modes = (("bounded-active", "source-off") if order == "on-first" else
                          ("source-off", "bounded-active"))
        if pair[1]["pair_order"] != order or tuple(
                row["source_mode"] for row in pair) != expected_modes:
            raise ValueError(f"pair {pair_id} order does not match its pair_order field")
    for alias in ("A", "C"):
        selected = [row for row in rows if row["receiver_alias"] == alias]
        on_first_pairs = {
            row["pair_id"] for row in selected if row["pair_order"] == "on-first"
        }
        if (len(selected) != 8 or
                sum(row["source_mode"] == "bounded-active" for row in selected) != 4 or
                len(on_first_pairs) != 2):
            raise ValueError(f"receiver {alias} schedule is not four balanced matched pairs")


def freeze(output: Path, preflight_dir: Path) -> dict[str, Any]:
    output = output.resolve()
    preflight_dir = preflight_dir.resolve()
    if output.exists():
        raise FileExistsError(f"refusing to overwrite preregistration: {output}")
    output.relative_to(ROOT.resolve())
    preflight_dir.relative_to(ROOT.resolve())

    collection, board_receipts, device_map = _load_preflight(preflight_dir)
    baseline = _read_json(BASELINE_PLAN)
    baseline_hash = _hash(BASELINE_PLAN)
    identities = device_map["identities"]
    baseline_identities = {
        "A": baseline["receivers"]["A"]["usb_identity_sha256"],
        "B": baseline["source_profile"]["usb_identity_sha256"],
        "C": baseline["receivers"]["C"]["usb_identity_sha256"],
    }
    if identities != baseline_identities:
        raise ValueError("fresh A/B/C USB fingerprints differ from the durable identity baseline")

    target = _artifact(
        "dist/rawburst-0.1.9/sdr8266-rx-rawburst-raw32-prepare-go-0.1.9.bin",
        "evidence/build/rx-rawburst-raw32-prepare-go-0.1.9.json",
        "sdr8266-rawburst019-build-receipt/1")
    restore_a = _artifact(
        "dist/rawburst-0.1.3/sdr8266-rx-rawburst-0.1.3.bin",
        "evidence/build/rx-rawburst-0.1.3.json")
    restore_c = _artifact(
        "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin",
        "evidence/build/rx-rawburst-460800-0.1.5.json")
    target_receipt = _read_json(ROOT / target["receipt_file"])
    map_path = ROOT / "evidence/build/rawburst-memory-map-0.1.9-raw32.json"
    map_receipt = _read_json(map_path)
    if (map_receipt.get("result") != "PASS" or
            map_receipt.get("elf_sha256") != target_receipt.get("elf_sha256") or
            target_receipt.get("linked_map_receipt_sha256") != _hash(map_path)):
        raise ValueError("0.1.9 linked map does not pass for the exact target ELF")

    implementation_hashes: dict[str, str] = {}
    for relative in sorted(REQUIRED_IMPLEMENTATION_FILES):
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"required implementation source is missing: {relative}")
        implementation_hashes[relative] = _source_hash(path)

    schedule = _schedule()
    _validate_schedule(schedule)
    receivers: dict[str, Any] = {}
    for alias in ("A", "C"):
        receipt = board_receipts[alias]["receipt"]
        receivers[alias] = {
            "port_at_preflight": device_map["ports"][alias],
            "usb_identity_sha256": identities[alias],
            "serial_baud_at_preflight": receipt["host_serial"]["baud"],
            "profile_before_install": receipt["firmware"],
            "preflight_receipt": {
                "file": board_receipts[alias]["file"],
                "sha256": board_receipts[alias]["sha256"],
            },
        }
    source_receipt = board_receipts["B"]["receipt"]
    plan = {
        "schema": "sdr8266-rawburst019-ready-go-preregistration/1",
        "mission": "SDR8266-RX-001",
        "result": "NOT-RUN",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scientific_question": (
            "On the same Board A/C receiver specimens with one identical 0.1.9 READY/GO build and fixed "
            "capture profile, does the mean-removed signed lower20 code-norm RMS reproduce a paired "
            "difference between Board B bounded-active source state and verified source-off state?"),
        "prior_art_and_novelty": (
            "This is a confirmatory same-hardware replication of the post-hoc exploratory lower20 metric "
            "from the registered 0.1.8 screen. The registered 0.1.8 upper-word prefill gate remains FAIL. "
            "The earlier lower20 comparison was active-higher in 16/16 pairs but was not preregistered; "
            "the separate C/B phase-slope experiment used different firmware/settings and is not pooled."),
        "interpretation_boundary": (
            "A PASS supports only a reproducible commanded-source-state-associated dimensionless lower20 "
            "code-domain response on these same boards. It is not independent hardware replication and "
            "does not isolate READY/GO as causal versus 0.1.8, establish ambient-RF absence, calibrated RF "
            "output/amplitude/frequency, exact RF/sample overlap, sample rate or generic I/Q recovery."),
        "device_scope": {
            "boards": "A/B/C are the three positively fingerprinted ESP8266EX / 4 MiB boards",
            "pico_or_esp8285_operation": False,
            "esp32_s3_operation": False,
            "ports_are_locators": True,
            "selected_ports": device_map["ports"],
            "unassigned_enumerated_ports": device_map["unassigned_enumerated_ports"],
            "unassigned_ports_opened": False,
        },
        "identity_baseline_plan": {
            "file": _relative(BASELINE_PLAN), "sha256": baseline_hash,
        },
        "receiver_profiles_before_install": {
            "A": {"version": "0.1.3", "cpu_mhz": 80, "baud": 115200,
                  "channel": 0, "rx_pll_offset_units": 0, "radio": "off"},
            "C": {"version": "0.1.5", "cpu_mhz": 160, "baud": 460800,
                  "channel": 0, "rx_pll_offset_units": 0, "radio": "off"},
        },
        "receiver_profile_during_run": {
            "firmware": "sdr8266-rawburst", "version": "0.1.9",
            "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
            "channel": 1, "sample_count": 2048,
            "sample_rate_hz_user_supplied": 40000000,
            "sample_rate_is_physical_measurement": False,
            "capture_encoding": "raw32-le-u32", "prefill": PREFILL,
            "receiver_pll_offset_units": 0, "source_pll_offset_units": 0,
            "ready_lease_ms": 1500, "maximum_host_ready_to_go_ms": 500,
            "required_host_estimated_gate_remaining_after_go_us": 10000,
            "radio_off_after_each_capture": True,
        },
        "source_profile": {
            "board_alias": "B", "port_at_preflight": device_map["ports"]["B"],
            "usb_identity_sha256": identities["B"],
            "serial_baud_at_preflight": source_receipt["host_serial"]["baud"],
            "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "cpu_mhz": 80, "chip": "ESP8266EX",
            "status_at_preflight": source_receipt["firmware"],
            "bounded_event": "one explicit TX 0.1.18 RAWBURST_WINDOW at channel 1 / nominal 2412 MHz for 30 ms",
            "hard_gate_deadline_ms": 100,
            "ask_code": 63, "apwr_code": 32,
            "maximum_bounded_events": 8,
            "start_disabled": True,
            "absolute_rf_output_calibrated": False,
        },
        "receivers": receivers,
        "schedule": schedule,
        "randomization": {
            "seed": SEED,
            "method": "receiver order pseudorandomized within four blocks; pair members remain adjacent",
            "pair_order": "each receiver has two bounded-active-first and two source-off-first pairs",
            "captures": 16, "matched_pairs": 8, "bounded_active_events": 8,
        },
        "controls": {
            "pair": "same receiver, block, prefill and firmware; one source-off and one bounded-active capture adjacent",
            "source_off": "Board B firmware radio-off status before receiver INIT, after READY/PREPARE, and after capture; ambient RF uncharacterized",
            "source_active": "Board B status checked off before start; start only after validated prefill READY; active gate checked immediately before GO; normal stop/shutdown checked",
            "receiver": "same 80 MHz / 115200 / channel 1 / 2048-word / centered profile on A and C",
            "pair_is_unit": "capture pair; 2048 sample words are within-capture observations, not independent replicates",
        },
        "protocol_safety_qualification": {
            "before_first_scheduled_capture": (
                "On Board A with Board B positively radio-off, issue two PREPAREs; reject one wrong-nonce GO "
                "and one correct-token GO after 1600 ms, verifying radio-off after each. No valid GO is sent."),
            "after_first_scheduled_capture": (
                "Replay that consumed capture's exact sequence/nonce once; require an ERR radio_off=1 response "
                "and fresh centered/off status. This is not another scheduled capture."),
            "source_transmission": "none during protocol probes; source port remains status-only and off",
        },
        "fixed_analysis": {
            "primary_metric": (
                "For each capture, independently decode signed 10-bit lower A/B code lanes, subtract each lane's "
                "capture mean, compute Euclidean code-norm RMS, divide by 512; pair metric is bounded-active "
                "RMS divided by the adjacent source-off RMS."),
            "threshold_ratio": PRIMARY_RATIO_THRESHOLD,
            "pass": "ratio >= 3.0 in at least 7/8 pairs and at least 3/4 pairs on each receiver",
            "fail": "ratio > 1.0 in at most 4/8 pairs, or ratio > 1.0 in at most 1/4 pairs for either receiver",
            "inconclusive": "any source-off RMS <= 1e-3 normalized code units, or neither frozen PASS nor FAIL rule",
            "control_rms_floor_normalized": CONTROL_RMS_FLOOR_NORMALIZED,
            "scope": "dimensionless lower20 code metric only; no sample-rate or RF calibration",
        },
        "stop_criteria": [
            "stop before any flash if identity, profile, source, preregistration, target image, build receipt, linked map, or exact restore artifact does not match",
            "stop immediately on any USB enumeration or fingerprint change; do not open unassigned CH340 COM28 or any S3/Pico endpoint",
            "stop on any firmware version, radio, center, channel, UART, map, or sample-count mismatch",
            "stop on invalid/missing PREPARE READY fields, prefill readback/CRC, nonce/sequence, expired lease, repeated GO, capture count/CRC/hash, guard, overrun, unwritten, or radio-off gate",
            "stop on source gate admission below the host-estimated 10 ms post-GO-line margin, malformed/unknown gate response, source stop failure, or any source-off status failure",
            "stop on first failed capture; no retries, replacements, or continued schedule",
            "always attempt and record all-board safe-off and exact A/C app-image restoration, including after interruption",
        ],
        "restoration": {
            "A": restore_a, "C": restore_c,
            "B": "retain TX 0.1.18, end with ESTOP/status and verify radio/gate/Wi-Fi off",
            "verification": "esptool --verify plus full app-image-length readback hash; fresh centered/off profile probes; final A/B/C safe-off",
            "scope": "app-image restoration only, not a full-flash dump or full-flash restore",
        },
        "preflight_receipts": {
            alias: {"file": value["file"], "sha256": value["sha256"]}
            for alias, value in board_receipts.items()
        },
        "preflight_collection_receipt": {
            "file": _relative(preflight_dir / "collection.json"),
            "sha256": _hash(preflight_dir / "collection.json"),
        },
        "preflight_enumerated_ch340_ports": collection["enumerated_ch340_ports"],
        "artifacts": {"rawburst019_target": target,
                      "restore_A": restore_a, "restore_C": restore_c},
        "target_image_sha256": target["image_sha256"],
        "raw32_map_receipt": {
            "file": _relative(map_path), "sha256": _hash(map_path),
        },
        "implementation_file_sha256": implementation_hashes,
        "outputs": {
            "installation_checkpoint": "installation.json",
            "run_order": "run-order.json",
            "analysis": "analysis.json",
            "independent_verification": "independent-verification.json",
            "restoration_checkpoint": "restoration.json",
        },
        "scope": (
            "Confirmatory same-hardware replication of one exploratory lower20 code metric on two ESP8266 "
            "receivers using one owned fixed source; not calibrated RF characterization or generic I/Q recovery."),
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
