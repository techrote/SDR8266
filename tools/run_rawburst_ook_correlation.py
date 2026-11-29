#!/usr/bin/env python3
"""Preregister and execute paired fixed-OOK gate-off/gate-on CAP20 captures."""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import capture_port


MISSION = "SDR8266-RX-001"
EXPERIMENT = "RAWBURST-OOK-SOURCE-CORRELATION-001"
SAMPLE_COUNT = 2048
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
CHANNEL = 1
BLOCK_COUNT = 12
SYMBOL_MS = 30
MIN_GATE_MARGIN_US = 2500
PAIR_ORDER_SEED = 82661129

CONDITIONS: tuple[dict[str, Any], ...] = (
    {"condition_id": "plus6_tx6_rx0", "tx": 6, "rx": 0,
     "relative": 6, "role": "positive-relative-plus6-primary"},
    {"condition_id": "plus6_tx12_rx6", "tx": 12, "rx": 6,
     "relative": 6, "role": "positive-relative-plus6-alternate-common-mode"},
    {"condition_id": "minus6_tx6_rx12", "tx": 6, "rx": 12,
     "relative": -6, "role": "negative-relative-near-control"},
    {"condition_id": "far18_tx6_rxminus12", "tx": 6, "rx": -12,
     "relative": 18, "role": "far-relative-control"},
)
CONDITION_BY_ID = {row["condition_id"]: row for row in CONDITIONS}


def _sequence() -> list[dict[str, Any]]:
    rng = random.Random(PAIR_ORDER_SEED)
    rows: list[dict[str, Any]] = []
    capture_index = 0
    for block in range(1, BLOCK_COUNT + 1):
        order = [row["condition_id"] for row in CONDITIONS]
        rng.shuffle(order)
        for position, condition_id in enumerate(order, start=1):
            pair_order = (1, 0) if block % 2 == 0 else (0, 1)
            for symbol_index in pair_order:
                capture_index += 1
                rows.append({
                    "capture_index": capture_index,
                    "block_index": block,
                    "position_in_block": position,
                    "pair_id": f"{block:02d}-{condition_id}",
                    "condition_id": condition_id,
                    "source_symbol_index": symbol_index,
                    "source_gate_expected": symbol_index,
                })
    return rows


def make_preregistration(created_utc: str | None = None) -> dict[str, Any]:
    return {
        "mission": MISSION,
        "experiment": EXPERIMENT,
        "claim_class": "PREREGISTRATION",
        "created_utc": created_utc or datetime.now(timezone.utc).isoformat(),
        "result": "RECORDED_BEFORE_SCAN",
        "purpose": (
            "Test whether finite ESP8266 rawburst captures distinguish the known off/on symbols "
            "of a bounded owner-controlled fixed OOK frame at two requested-relative +6 settings, "
            "with requested-relative -6 and +18 controls."
        ),
        "devices": {
            "receiver": "Board B / COM24 / rawburst RX 0.1.1",
            "source": "Board A / COM21 / fixed TX 0.1.19 OOK frame",
        },
        "channel": CHANNEL,
        "center_frequency_hz_nominal": 2_412_000_000,
        "source_profile": {
            "firmware_version": "0.1.19",
            "mode": "fixed-ook-frame profile 0, bytes 55 d3 01 a5 f5",
            "symbol_rate_bps_nominal": 1000 / SYMBOL_MS,
            "symbol_ms": SYMBOL_MS,
            "off_symbol_index": 0,
            "on_symbol_index": 1,
            "on_gate_code": 63,
            "off_gate": "tone gate disabled while radio remains explicitly armed and frame active",
            "ask_code_readback_required": 63,
            "stop": "TX STOP immediately after receiver DATA header; emergency stop on any failure",
            "startup_radio_state": "off; explicit arm and start required",
            "calibrated_rf_power": False,
        },
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "conditions": [
            {
                "condition_id": row["condition_id"],
                "source_pll_offset_units_requested": row["tx"],
                "receiver_pll_offset_units_requested": row["rx"],
                "relative_tx_to_rx_pll_offset_units_requested": row["relative"],
                "role": row["role"],
            }
            for row in CONDITIONS
        ],
        "balanced_block_count": BLOCK_COUNT,
        "condition_order_seed": PAIR_ORDER_SEED,
        "pair_order": "Gate-off then gate-on for odd blocks; gate-on then gate-off for even blocks, separately within each condition pair.",
        "sequence": _sequence(),
        "primary_metric": "paired gate-on minus gate-off centered complex RMS (dimensionless signed-code units)",
        "secondary_metrics": [
            "paired gate-on minus gate-off raw RMS squared",
            "paired gate-on minus gate-off DC magnitude",
            "paired gate-on minus gate-off centered RMS",
        ],
        "decision_rules": {
            "minimum_pairs_per_condition": BLOCK_COUNT,
            "condition_source_correlation_threshold": "at least 10 of 12 paired centered-RMS deltas are positive and median delta is positive",
            "relative_plus6_support": "both +6 conditions meet source-correlation threshold while -6 and +18 controls each have at most 7 of 12 positive pairs and median delta <= 0",
            "otherwise": "report each condition and classify the overall relative-setting claim INCONCLUSIVE; do not discard weak or negative records",
        },
        "scope": (
            "This paired source-state association uses finite code-domain captures and register readback. "
            "It cannot establish calibrated RF amplitude, carrier frequency, sensitivity, bandwidth, "
            "compliance or continuous reception. RX PLL readback is unavailable; requested offsets and "
            "the supplied 40 MS/s rate are uncalibrated."
        ),
    }


def validate_preregistration(plan: dict[str, Any]) -> None:
    if (plan.get("experiment") != EXPERIMENT or
            plan.get("claim_class") != "PREREGISTRATION" or
            plan.get("result") != "RECORDED_BEFORE_SCAN"):
        raise ValueError("not a preregistered OOK source-correlation plan")
    expected = make_preregistration(plan.get("created_utc"))
    for key in ("conditions", "sequence", "balanced_block_count", "pair_order",
                "condition_order_seed", "sample_count", "sample_rate_hz_user_supplied",
                "sample_rate_is_physical_measurement", "primary_metric", "decision_rules"):
        if plan.get(key) != expected[key]:
            raise ValueError(f"preregistration {key} differs from the fixed experiment plan")


def write_preregistration(path: Path) -> dict[str, Any]:
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"refusing to overwrite preregistration: {path}")
    plan = make_preregistration()
    validate_preregistration(plan)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")
    return plan


def _portable(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def run_scan(receiver_port: str, source_port: str, preregistration_path: Path,
             output_dir: Path, *,
             capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    if not receiver_port.strip() or not source_port.strip() or receiver_port.casefold() == source_port.casefold():
        raise ValueError("explicit distinct receiver and source ports are required")
    plan_path = Path(preregistration_path).resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    validate_preregistration(plan)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"scan output directory must be empty: {output_dir}")
    capture_fn = capture_fn or capture_port
    captures: list[dict[str, Any]] = []
    for schedule in plan["sequence"]:
        index = int(schedule["capture_index"])
        condition = CONDITION_BY_ID[str(schedule["condition_id"])]
        symbol_index = int(schedule["source_symbol_index"])
        stem = (f"ook-{index:03d}-{schedule['condition_id']}-"
                f"tx{condition['tx']}-rx{condition['rx']}-sym{symbol_index}")
        payload = output_dir / f"{stem}.cap20"
        sidecar = payload.with_suffix(payload.suffix + ".capture.json")
        if payload.exists() or sidecar.exists():
            raise FileExistsError(f"refusing to overwrite capture: {stem}")
        row = {
            **schedule,
            "source_pll_offset_units_requested": condition["tx"],
            "receiver_pll_offset_units_requested": condition["rx"],
            "relative_tx_to_rx_pll_offset_units_requested": condition["relative"],
            "capture_file": _portable(payload),
            "capture_receipt_file": _portable(sidecar),
        }
        try:
            receipt = capture_fn(
                receiver_port, payload, channel=CHANNEL,
                sample_count=SAMPLE_COUNT,
                sample_rate_hz=SAMPLE_RATE_ASSUMPTION_HZ,
                source_label="Owner-authorized fixed TX 0.1.19 OOK symbol correlation experiment",
                baud=115200, timeout_s=10.0, source_port=source_port,
                source_pll_offset_units=condition["tx"],
                receiver_pll_offset_units=condition["rx"],
                source_symbol_index=symbol_index,
            )
            if not payload.is_file() or not sidecar.is_file():
                raise RuntimeError("capture returned without payload and receipt sidecar")
            row.update({
                "capture_result": receipt.get("result", "UNKNOWN"),
                "payload_sha256": receipt.get("payload_sha256"),
                "software_shutdown_and_restore_checks_passed": receipt.get("result") == "PASS",
            })
        except Exception as exc:
            row.update({
                "capture_result": "FAIL",
                "failure": {"type": type(exc).__name__, "message": str(exc)},
                "software_shutdown_and_restore_checks_passed": False,
            })
            recovery = getattr(exc, "capture_recovery", None)
            if isinstance(recovery, dict):
                row["recovery"] = recovery
                row["software_shutdown_and_restore_checks_passed"] = (
                    recovery.get("receiver", {}).get("radio_off_verified") is True and
                    recovery.get("receiver", {}).get("pll_center_verified") is True and
                    recovery.get("source", {}).get("radio_off_verified") is True and
                    recovery.get("source", {}).get("pll_offset_center_restore_verified") is True
                )
        captures.append(row)
    complete = all(row["capture_result"] == "PASS" for row in captures)
    run = {
        "mission": MISSION,
        "experiment": EXPERIMENT,
        "claim_class": "PHYSICAL",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS" if complete else "INCOMPLETE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": _portable(plan_path),
        "receiver_port": receiver_port,
        "source_port": source_port,
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "sequence": captures,
        "capture_count": len(captures),
        "condition_counts": {
            row["condition_id"]: sum(
                capture["condition_id"] == row["condition_id"] and
                capture["source_symbol_index"] in {0, 1}
                for capture in captures
            ) // 2 for row in CONDITIONS
        },
        "pairs_per_condition": BLOCK_COUNT,
        "scope": "Physical capture accounting; the analyzer validates every payload hash, source symbol/gate readback, stop, and center restore.",
    }
    receipt_path = output_dir / "scan-run.json"
    if receipt_path.exists():
        raise FileExistsError(f"refusing to overwrite {receipt_path}")
    run["receipt_file"] = _portable(receipt_path)
    receipt_path.write_text(json.dumps(run, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-preregistration", type=Path)
    parser.add_argument("--preregistration", type=Path)
    parser.add_argument("--receiver-port")
    parser.add_argument("--source-port")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.write_preregistration:
        plan = write_preregistration(args.write_preregistration)
        print(json.dumps(plan, indent=2, sort_keys=True))
        return 0
    if not all((args.preregistration, args.receiver_port, args.source_port, args.output_dir)):
        parser.error("physical run requires --preregistration, --receiver-port, --source-port and --output-dir")
    run = run_scan(args.receiver_port, args.source_port, args.preregistration, args.output_dir)
    print(json.dumps(run, indent=2, sort_keys=True))
    return 0 if run["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
