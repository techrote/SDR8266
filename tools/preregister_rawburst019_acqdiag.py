#!/usr/bin/env python3
"""Freeze an eight-capture RAW32 0.1.9 acquisition/content diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from preregister_rawburst019_ready_go import (  # noqa: E402
    BASELINE_PLAN, _artifact, _hash, _load_preflight, _read_json, _relative,
    _source_hash,
)

SCHEMA = "sdr8266-rawburst019-acqdiag-preregistration/1"
SEED = 0xACD019
SAMPLE_COUNT = 2048
PREFILL = "0x5AA"
TARGET_IMAGE = "dist/rawburst-0.1.9/sdr8266-rx-rawburst-raw32-prepare-go-0.1.9.bin"
TARGET_RECEIPT = "evidence/build/rx-rawburst-raw32-prepare-go-0.1.9.json"
MAP_RECEIPT = "evidence/build/rawburst-memory-map-0.1.9-raw32.json"
RESTORE_C_IMAGE = "dist/rawburst-0.1.5/sdr8266-rx-rawburst-460800-0.1.5.bin"
RESTORE_C_RECEIPT = "evidence/build/rx-rawburst-460800-0.1.5.json"
IMPLEMENTATION_FILES = (
    "python/sdr8266/rawburst_capture.py",
    "python/sdr8266/rawburst_gates.py",
    "python/sdr8266/rawburst019.py",
    "python/sdr8266/rawburst_replay.py",
    "python/sdr8266/rawburst019_acqdiag.py",
    "tools/rawburst019_acqdiag_common.py",
    "tools/preregister_rawburst019_acqdiag.py",
    "tools/install_rawburst019_acqdiag_receiver.py",
    "tools/run_rawburst019_acqdiag.py",
    "tools/restore_rawburst019_acqdiag_receiver.py",
    "tools/analyze_rawburst019_acqdiag.py",
)


def _implementation_hashes() -> dict[str, str]:
    result = {}
    for relative in IMPLEMENTATION_FILES:
        path = ROOT / relative
        if not path.is_file():
            raise FileNotFoundError(f"implementation file is missing: {relative}")
        result[relative] = _source_hash(path)
    return result


def _expected_schedule() -> list[dict[str, Any]]:
    rng = random.Random(SEED)
    pairs: list[dict[str, Any]] = []
    for offset in (0, 12):
        orders = ["on-first", "off-first"]
        rng.shuffle(orders)
        for repetition, order in enumerate(orders, start=1):
            pairs.append({
                "pair_id": f"RX{offset:+03d}-P{repetition}",
                "receiver_pll_offset_units": offset,
                "pair_order": order,
                "repetition": repetition,
            })
    rng.shuffle(pairs)
    rows: list[dict[str, Any]] = []
    for pair in pairs:
        sequence = len(rows) + 1
        modes = ("bounded-active", "source-off")
        if pair["pair_order"] == "off-first":
            modes = tuple(reversed(modes))
        for mode in modes:
            rows.append({
                "sequence": len(rows) + 1,
                "pair_id": pair["pair_id"],
                "receiver_alias": "C",
                "receiver_pll_offset_units": pair["receiver_pll_offset_units"],
                "block": pair["repetition"],
                "pair_order": pair["pair_order"],
                "source_mode": mode,
                "prefill": PREFILL,
            })
    return rows


def _schedule() -> list[dict[str, Any]]:
    rows = _expected_schedule()
    _validate_schedule(rows)
    return rows


def _validate_schedule(rows: Any) -> None:
    if not isinstance(rows, list) or len(rows) != 8:
        raise ValueError("diagnostic schedule must contain exactly eight captures")
    pairs: dict[str, list[dict[str, Any]]] = {}
    for sequence, row in enumerate(rows, start=1):
        if (not isinstance(row, dict) or row.get("sequence") != sequence or
                isinstance(row.get("sequence"), bool) or
                row.get("receiver_alias") != "C" or
                row.get("receiver_pll_offset_units") not in {0, 12} or
                row.get("source_mode") not in {"bounded-active", "source-off"} or
                row.get("pair_order") not in {"on-first", "off-first"} or
                row.get("prefill") != PREFILL):
            raise ValueError(f"invalid acquisition diagnostic schedule row {sequence}")
        pairs.setdefault(str(row.get("pair_id")), []).append(row)
    if len(pairs) != 4:
        raise ValueError("diagnostic requires exactly four adjacent active/off pairs")
    for pair_id, members in pairs.items():
        if (len(members) != 2 or
                {row["source_mode"] for row in members} != {"bounded-active", "source-off"} or
                members[1]["sequence"] != members[0]["sequence"] + 1 or
                len({(row["receiver_pll_offset_units"], row["receiver_alias"],
                      row["prefill"], row["block"], row["pair_order"])
                     for row in members}) != 1):
            raise ValueError(f"pair {pair_id} does not preserve its adjacent matched conditions")
        expected_modes = ("bounded-active", "source-off") if members[0]["pair_order"] == "on-first" else ("source-off", "bounded-active")
        if tuple(row["source_mode"] for row in members) != expected_modes:
            raise ValueError(f"pair {pair_id} does not follow its registered order")
    for offset in (0, 12):
        selected = [pair for pair in pairs.values() if pair[0]["receiver_pll_offset_units"] == offset]
        if (len(selected) != 2 or
                {pair[0]["pair_order"] for pair in selected} != {"on-first", "off-first"} or
                {pair[0]["block"] for pair in selected} != {1, 2}):
            raise ValueError(f"offset {offset} requires two pairs with counterbalanced source order")
    expected = _expected_schedule()
    if json.dumps(rows, sort_keys=True, separators=(",", ":")) != json.dumps(
            expected, sort_keys=True, separators=(",", ":")):
        raise ValueError("diagnostic schedule differs from the preregistered seeded order")


def build_plan(preflight_dir: Path) -> dict[str, Any]:
    preflight_dir = preflight_dir.resolve()
    preflight_dir.relative_to(ROOT.resolve())
    collection, receipts, identities = _load_preflight(preflight_dir)
    baseline = _read_json(ROOT / BASELINE_PLAN)
    baseline_identities = {
        "A": baseline["receivers"]["A"]["usb_identity_sha256"],
        "B": baseline["source_profile"]["usb_identity_sha256"],
        "C": baseline["receivers"]["C"]["usb_identity_sha256"],
    }
    if identities["identities"] != baseline_identities:
        raise ValueError("fresh preflight identities differ from the durable A/B/C baseline")
    target = _artifact(TARGET_IMAGE, TARGET_RECEIPT,
                       "sdr8266-rawburst019-build-receipt/1")
    restore_c = _artifact(RESTORE_C_IMAGE, RESTORE_C_RECEIPT)
    map_path = ROOT / MAP_RECEIPT
    map_receipt = _read_json(map_path)
    if map_receipt.get("result") != "PASS":
        raise ValueError("0.1.9 RAW32 memory map receipt did not pass")
    statuses = {alias: receipts[alias]["receipt"] for alias in "ABC"}
    source = statuses["B"]["firmware"]
    receiver = statuses["C"]["firmware"]
    if (receiver.get("version") != "0.1.5" or receiver.get("cpu_mhz") != 160 or
            receiver.get("radio") != "off" or statuses["C"]["host_serial"].get("baud") != 460800):
        raise ValueError("Board C must be at the centered/off rawburst 0.1.5 restoration profile")
    if (source.get("version") != "0.1.18" or source.get("radio") != "off" or
            source.get("tx_pll_offset_units") != 0 or
            statuses["B"]["host_serial"].get("baud") != 115200):
        raise ValueError("Board B must be at the stopped/off TX 0.1.18 source profile")
    board_c_port = statuses["C"]["port"]
    board_b_port = statuses["B"]["port"]
    schedule = _schedule()
    report = {
        "schema": SCHEMA,
        "mission": "SDR8266-RX-001",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "NOT-RUN",
        "scientific_question": (
            "On Board C with one RAW32 0.1.9 image, do finite decoded code diversity, "
            "mean-removed RMS, lag-one coherence and phase slope vary between requested "
            "RX offset 0 and +12, and between Board B bounded-active and verified source-off?"
        ),
        "scope": (
            "Eight-capture acquisition/content diagnostic on one receiver specimen; "
            "requested PLL units are uncalibrated and no absolute RF/sample-clock conclusion follows."
        ),
        "device_scope": {
            "boards": "A/B/C are the three positively fingerprinted ESP8266EX / 4 MiB boards",
            "selected_ports": {"A": statuses["A"]["port"], "B": board_b_port, "C": board_c_port},
            "esp32_s3_operation": False,
            "pico_or_esp8285_operation": False,
            "ports_are_locators": True,
            "unassigned_enumerated_ports": identities["unassigned_enumerated_ports"],
            "unassigned_ports_opened": False,
        },
        "preflight_collection_receipt": {
            "file": _relative(preflight_dir / "collection.json"),
            "sha256": _hash(preflight_dir / "collection.json"),
        },
        "preflight_receipts": {
            alias: {"file": _relative(preflight_dir / f"board-{alias.lower()}.json"),
                   "sha256": _hash(preflight_dir / f"board-{alias.lower()}.json")}
            for alias in "ABC"
        },
        "usb_identity_sha256_by_alias": identities["identities"],
        "identity_baseline_plan": {
            "file": _relative(ROOT / BASELINE_PLAN), "sha256": _hash(ROOT / BASELINE_PLAN),
        },
        "implementation_file_sha256": _implementation_hashes(),
        "artifacts": {
            "rawburst019_target": target,
            "restore_C": restore_c,
            "raw32_map_receipt": {"file": MAP_RECEIPT, "sha256": _hash(map_path)},
        },
        "receiver_profile_during_run": {
            "board_alias": "C", "firmware": "sdr8266-rawburst", "version": "0.1.9",
            "cpu_mhz": 80, "serial_baud": 115200, "serial_format": "8N1",
            "channel": 1, "sample_count": SAMPLE_COUNT, "prefill": PREFILL,
            "receiver_pll_offset_units": [0, 12], "source_pll_offset_units": 0,
            "capture_encoding": "raw32-le-u32", "radio_off_after_each_capture": True,
            "ready_lease_ms": 1500, "sample_rate_hz_user_supplied": 40_000_000,
            "sample_rate_is_physical_measurement": False,
        },
        "source_profile": {
            "board_alias": "B", "firmware": "sdr8266-tx-fixed-2412", "version": "0.1.18",
            "port_at_preflight": board_b_port, "usb_identity_sha256": identities["identities"]["B"],
            "cpu_mhz": 80, "serial_baud": 115200, "channel": 1,
            "nominal_channel_center_mhz": 2412, "tone_k": 0,
            "apwr_code": 32, "ask_code": 63,
            "pulse_duration_ms": 30,
            "bounded_event": "one explicit RAWBURST_WINDOW at channel 1 / nominal 2412 MHz for 30 ms",
            "maximum_bounded_events": 4, "start_disabled": True,
            "absolute_rf_output_calibrated": False,
        },
        "controls": {
            "pair": "same Board C, image, count, prefill and source/receiver profile; one source-off and one bounded-active capture adjacent",
            "offsets": "requested RX units 0 and +12; Board B TX offset remains 0",
            "pair_order": "each offset has one active-first and one source-off-first pair",
            "source_off": "Board B firmware status checked off before INIT, after READY/PREPARE and after capture; ambient RF uncharacterized",
            "offset_plus_12": (
                "+12 is an exploratory requested receiver setting, not a validated positive control; "
                "its active-content screen is descriptive and does not gate the centered or paired results"
            ),
        },
        "randomization": {
            "seed": SEED, "captures": 8, "matched_pairs": 4,
            "bounded_active_events": 4,
            "method": "pair order randomized across RX offsets; within each offset, one pair is active-first and one source-off-first",
        },
        "fixed_analysis": {
            "per_capture": [
                "unique signed lower-20 A/B code pairs",
                "complex code mean",
                "mean-removed complex RMS normalized by signed-10-bit full scale",
                "lag-one coherence and phase slope in cycles/sample",
            ],
            "control_rms_floor_normalized": 0.001,
            "offset12_active_consistency_minimum_lag1_coherence": 0.8,
            "minimum_active_to_off_rms_ratio": 3.0,
            "offset12_active_content_consistency_screen": (
                "Descriptive PASS only if both +12 bounded-active records have mean-removed RMS > 0.001, "
                "lag-one coherence >= 0.8, and phase slopes with the same nonzero sign; failure is reported "
                "separately and does not gate either offset's matched-pair result"
            ),
            "source_response_by_offset": (
                "evaluate only pairs whose source-off RMS > 0.001; a diagnostic PASS requires "
                "both valid active/off ratios >= 3.0; insufficient control RMS or fewer than "
                "two valid pairs is INCONCLUSIVE"
            ),
            "scope": "descriptive/code-domain diagnostic only; no significance, RF, or sample-clock calibration",
        },
        "schedule": schedule,
        "restoration": {
            "C": restore_c,
            "A": "leave original rawburst 0.1.3 installed and radio-off; status-check only",
            "B": "retain TX 0.1.18; finish with ESTOP/status, gate and radio-off checks",
            "verification": "C exact app-image write verification/readback and restored-profile check; A/B/C final safe-off",
            "scope": "app-image restoration only; not a full-flash dump or restore",
        },
        "stop_criteria": [
            "stop before any flash if identity, profile, preflight, plan, target image, build receipt, map or exact C restore artifact differs",
            "stop immediately on any USB enumeration/fingerprint change; leave unassigned COM28 and all S3/Pico endpoints unopened",
            "stop on any receiver/source firmware, CPU, baud, channel, count, prefill or offset mismatch",
            "stop on any invalid READY field, prefill readback, sequence/nonce/lease, replay, CRC/hash/count, guard, overrun/unwritten, radio-off or source status gate",
            "stop on source GO admission below the host-estimated 10 ms margin, malformed gate response, source stop failure or source-off status failure",
            "stop on the first failed capture; never retry or replace a row",
            "always attempt C restoration and verify A/B/C safe-off, including after interruption",
        ],
        "interpretation_boundary": (
            "A passing diagnostic supports only repeatable differences in decoded code statistics on Board C under the requested settings. "
            "It does not establish RF output, absolute carrier offset, sample rate, RF absence, independent hardware replication or generic I/Q semantics."
        ),
        "outputs": {
            "installation_checkpoint": "installation.json", "run_order": "run/run-order.json",
            "analysis": "run/analysis.json", "restoration_checkpoint": "restoration.json",
        },
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-dir", type=Path, required=True,
                        help="fresh status-only A/B/C collection directory")
    parser.add_argument("--output", type=Path, required=True,
                        help="new preregistration JSON path inside the repository")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        output.relative_to(ROOT.resolve())
        if output.exists():
            raise FileExistsError(f"refusing to overwrite frozen plan {output}")
        plan = build_plan(args.preflight_dir)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8", newline="\n")
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "result": "PASS", "plan": str(output), "schema": plan["schema"],
        "captures": len(plan["schedule"]), "active_events": plan["randomization"]["bounded_active_events"],
        "preflight_sha256": plan["preflight_collection_receipt"]["sha256"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
