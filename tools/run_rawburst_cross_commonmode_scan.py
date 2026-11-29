#!/usr/bin/env python3
"""Preregister and run a five-condition, common-mode rawburst comparison."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from sdr8266.rawburst_capture import capture_port


MISSION = "SDR8266-RX-001"
SAMPLE_COUNT = 2048
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
CHANNEL = 1
BLOCK_COUNT = 12
CAPTURE_WINDOW_MS = 30
SDK_GATE_DEADLINE_MS = 100
MIN_CAPTURE_GATE_MARGIN_US = 2500

CONDITIONS: tuple[dict[str, Any], ...] = (
    {
        "condition_id": "plus6_tx6_rx0",
        "source_pll_offset_units_requested": 6,
        "receiver_pll_offset_units_requested": 0,
        "relative_tx_to_rx_pll_offset_units_requested": 6,
        "role": "positive-relative-plus6-primary-rx-zero",
        "matched_far_control_condition_id": "far18_tx6_rxminus12",
    },
    {
        "condition_id": "plus6_tx12_rx6",
        "source_pll_offset_units_requested": 12,
        "receiver_pll_offset_units_requested": 6,
        "relative_tx_to_rx_pll_offset_units_requested": 6,
        "role": "positive-relative-plus6-alternate-common-mode",
        "matched_far_control_condition_id": "far18_tx12_rxminus6",
    },
    {
        "condition_id": "minus6_tx6_rx12",
        "source_pll_offset_units_requested": 6,
        "receiver_pll_offset_units_requested": 12,
        "relative_tx_to_rx_pll_offset_units_requested": -6,
        "role": "negative-relative-near-control",
        "matched_far_control_condition_id": "far18_tx6_rxminus12",
    },
    {
        "condition_id": "far18_tx6_rxminus12",
        "source_pll_offset_units_requested": 6,
        "receiver_pll_offset_units_requested": -12,
        "relative_tx_to_rx_pll_offset_units_requested": 18,
        "role": "far-control-matched-to-tx6",
        "matched_far_control_condition_id": None,
    },
    {
        "condition_id": "far18_tx12_rxminus6",
        "source_pll_offset_units_requested": 12,
        "receiver_pll_offset_units_requested": -6,
        "relative_tx_to_rx_pll_offset_units_requested": 18,
        "role": "far-control-matched-to-tx12",
        "matched_far_control_condition_id": None,
    },
)
CONDITION_IDS = tuple(condition["condition_id"] for condition in CONDITIONS)
CONDITION_BY_ID = {condition["condition_id"]: condition for condition in CONDITIONS}

ANALYSIS_THRESHOLDS = {
    "minimum_lag_one_coherence_for_diagnostic_eligibility": 0.8,
    "minimum_repeats_per_condition": 12,
    "control_minimum_dominant_sign_fraction": 11 / 12,
    "positive_to_matched_far_mad_ratio_for_support": 3.0,
    "positive_deviation_exceeds_matched_far_fraction_for_support": 2 / 3,
    "near_to_matched_far_mad_ratio_for_not_observed": 1.5,
    "not_observed_max_sign_reversals": 1,
    "not_observed_max_block_deviation_fraction": 0.5,
}


def balanced_condition_sequence() -> tuple[str, ...]:
    """Rotate the five conditions; each setting occupies positions evenly."""
    ordered: list[str] = []
    width = len(CONDITION_IDS)
    for block in range(BLOCK_COUNT):
        shift = block % width
        order = CONDITION_IDS[shift:] + CONDITION_IDS[:shift]
        ordered.extend(order)
    return tuple(ordered)


def make_preregistration(created_utc: str | None = None) -> dict[str, Any]:
    sequence = balanced_condition_sequence()
    rows = [
        {
            "capture_index": index,
            "block_index": (index - 1) // len(CONDITION_IDS) + 1,
            "position_in_block": (index - 1) % len(CONDITION_IDS) + 1,
            "condition_id": condition_id,
        }
        for index, condition_id in enumerate(sequence, start=1)
    ]
    return {
        "mission": MISSION,
        "experiment": "RAWBURST-CROSS-COMMONMODE-PLUS6-001",
        "claim_class": "PREREGISTRATION",
        "created_utc": created_utc or datetime.now(timezone.utc).isoformat(),
        "result": "RECORDED_BEFORE_SCAN",
        "purpose": (
            "Determine whether the observed requested-relative +6 phase-slope spread follows "
            "the relative setting across common-mode RX/TX requests, or is specific to the RX-zero path."
        ),
        "devices": {
            "receiver": "Board B / COM24 / rawburst RX 0.1.1",
            "source": "Board A / COM21 / TX 0.1.18 RAWBURST_WINDOW",
        },
        "channel": CHANNEL,
        "center_frequency_hz_nominal": 2_412_000_000,
        "source_profile": {
            "transmitter_profile": "single fixed-tone 30 ms capture-window pulse",
            "firmware_version": "0.1.18",
            "ask_input_code": 63,
            "apwr_input_code": 32,
            "radio_off_at_boot": True,
            "explicit_arm_and_start_required": True,
            "window_ms": CAPTURE_WINDOW_MS,
            "independent_sdk_gate_deadline_ms": SDK_GATE_DEADLINE_MS,
            "minimum_conservative_gate_margin_us": MIN_CAPTURE_GATE_MARGIN_US,
            "calibrated_rf_power": False,
        },
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "conditions": [dict(condition) for condition in CONDITIONS],
        "balanced_block_count": BLOCK_COUNT,
        "sequence": rows,
        "analysis": {
            **ANALYSIS_THRESHOLDS,
            "centered_rms_relative_and_dc_magnitude_relative": (
                "report for every capture and by group; diagnostic only; do not discard weak-energy records"
            ),
            "coherence_interpretation": (
                "eligibility screen only; high coherence does not prove a source-dominated tone"
            ),
            "classification": (
                "Compare each +6 condition with its TX-matched +18 control. Positive-relative support "
                "requires both +6 conditions to meet the MAD and block criteria, the -6 group to remain "
                "within the not-observed thresholds relative to its TX+6 far control, and both far controls "
                "to meet the sign-consistency threshold. Report a one-condition-only increase as common-mode "
                "or RX-zero-path-specific and INCONCLUSIVE for a general relative-offset effect."
            ),
        },
        "independence": (
            "Analyze these 60 captures as a separate experiment. Do not pool with the prior five TX sweeps "
            "or the 36-capture fixed-TX/RX-offset screen."
        ),
        "scope": (
            "Requested PLL units and the 40 MS/s replay rate are uncalibrated. The RX PLL helper has no "
            "hardware readback. This sample-domain comparison cannot establish absolute frequency, RF power, "
            "sensitivity, bandwidth, continuous acquisition or compliance."
        ),
    }


def validate_preregistration(plan: dict[str, Any]) -> None:
    if (plan.get("claim_class") != "PREREGISTRATION" or
            plan.get("result") != "RECORDED_BEFORE_SCAN" or
            plan.get("experiment") != "RAWBURST-CROSS-COMMONMODE-PLUS6-001"):
        raise ValueError("plan is not the fixed cross-common-mode preregistration")
    if plan.get("conditions") != [dict(condition) for condition in CONDITIONS]:
        raise ValueError("preregistered conditions do not match the reviewed five-setting matrix")
    if plan.get("balanced_block_count") != BLOCK_COUNT:
        raise ValueError("preregistered block count is not 12")
    if plan.get("sequence") != make_preregistration(plan.get("created_utc"))["sequence"]:
        raise ValueError("preregistered order is not the balanced five-condition rotation")
    if (plan.get("sample_count") != SAMPLE_COUNT or
            plan.get("sample_rate_hz_user_supplied") != SAMPLE_RATE_ASSUMPTION_HZ or
            plan.get("sample_rate_is_physical_measurement") is not False):
        raise ValueError("preregistered sample configuration changed")
    if plan.get("analysis") != make_preregistration(plan.get("created_utc"))["analysis"]:
        raise ValueError("preregistered analysis thresholds or interpretation changed")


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


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _signed_name(value: int) -> str:
    sign = "plus" if value > 0 else "minus" if value < 0 else "center"
    return f"{sign}{abs(value):02d}"


def run_scan(receiver_port: str, source_port: str, preregistration_path: Path,
             output_dir: Path, *,
             capture_fn: Callable[..., dict[str, Any]] | None = None) -> dict[str, Any]:
    """Execute all preregistered attempts; keep failures and recovery receipts."""
    if not receiver_port.strip() or not source_port.strip():
        raise ValueError("explicit receiver and source ports are required")
    if receiver_port.casefold() == source_port.casefold():
        raise ValueError("receiver and source ports must identify different boards")
    preregistration_path = Path(preregistration_path).resolve()
    plan = json.loads(preregistration_path.read_text(encoding="utf-8"))
    validate_preregistration(plan)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError(f"scan output directory must be empty: {output_dir}")
    capture_fn = capture_fn or capture_port
    source_label = (
        "Owner-authorized peer fixed TX 0.1.18 30 ms channel-1 capture-window pulse; "
        "cross-common-mode relative-offset comparison"
    )

    captures: list[dict[str, Any]] = []
    for schedule in plan["sequence"]:
        index = int(schedule["capture_index"])
        condition_id = str(schedule["condition_id"])
        condition = CONDITION_BY_ID[condition_id]
        tx_offset = int(condition["source_pll_offset_units_requested"])
        rx_offset = int(condition["receiver_pll_offset_units_requested"])
        stem = (
            f"commonmode-{index:02d}-{condition_id}-"
            f"tx-{_signed_name(tx_offset)}-rx-{_signed_name(rx_offset)}"
        )
        payload_path = output_dir / f"{stem}.cap20"
        receipt_path = payload_path.with_suffix(payload_path.suffix + ".capture.json")
        if payload_path.exists() or receipt_path.exists():
            raise FileExistsError(f"refusing to overwrite capture: {stem}")
        row: dict[str, Any] = {
            **schedule,
            "source_pll_offset_units_requested": tx_offset,
            "receiver_pll_offset_units_requested": rx_offset,
            "relative_tx_to_rx_pll_offset_units_requested": (
                tx_offset - rx_offset
            ),
            "capture_file": _relative(payload_path),
            "capture_receipt_file": _relative(receipt_path),
        }
        try:
            receipt = capture_fn(
                receiver_port,
                payload_path,
                channel=CHANNEL,
                sample_count=SAMPLE_COUNT,
                sample_rate_hz=SAMPLE_RATE_ASSUMPTION_HZ,
                source_label=source_label,
                baud=115200,
                timeout_s=10.0,
                source_port=source_port,
                source_pll_offset_units=tx_offset,
                receiver_pll_offset_units=rx_offset,
            )
            if not payload_path.is_file() or not receipt_path.is_file():
                raise RuntimeError("capture returned without payload and capture receipt")
            row["capture_result"] = receipt.get("result", "UNKNOWN")
            row["payload_sha256"] = receipt.get("payload_sha256")
            row["software_shutdown_and_restore_checks_passed"] = (
                receipt.get("result") == "PASS"
            )
        except Exception as exc:  # retain every attempt and proceed through the balanced schedule
            row["capture_result"] = "FAIL"
            row["failure"] = {"type": type(exc).__name__, "message": str(exc)}
            recovery = getattr(exc, "capture_recovery", None)
            if isinstance(recovery, dict):
                row["recovery"] = recovery
                receiver = recovery.get("receiver", {})
                source = recovery.get("source", {})
                row["software_shutdown_and_restore_checks_passed"] = (
                    receiver.get("radio_off_verified") is True and
                    receiver.get("pll_center_verified") is True and
                    source.get("radio_off_verified") is True and
                    source.get("pll_offset_center_restore_verified") is True
                )
            else:
                row["software_shutdown_and_restore_checks_passed"] = False
        captures.append(row)

    complete = all(row.get("capture_result") == "PASS" for row in captures)
    run_receipt = {
        "mission": MISSION,
        "experiment": plan["experiment"],
        "claim_class": "PHYSICAL",
        "result": "CAPTURES_COMPLETE_PENDING_ANALYSIS" if complete else "INCOMPLETE",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "preregistration_file": _relative(preregistration_path),
        "receiver_port": receiver_port,
        "source_port": source_port,
        "channel": CHANNEL,
        "center_frequency_hz_nominal": 2_412_000_000,
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "condition_definitions": [dict(condition) for condition in CONDITIONS],
        "sequence": captures,
        "capture_count": len(captures),
        "balanced_block_count": BLOCK_COUNT,
        "minimum_repeats_per_condition": BLOCK_COUNT,
        "condition_counts": {
            condition_id: sum(row["condition_id"] == condition_id for row in captures)
            for condition_id in CONDITION_IDS
        },
        "source_capture_window_ms": CAPTURE_WINDOW_MS,
        "source_sdk_gate_deadline_ms": SDK_GATE_DEADLINE_MS,
        "scope": (
            "Run accounting only. Analyze ordered, hash-checked sidecars separately. The live TX gate "
            "readback is not a timestamp for the internal sample trigger. RX PLL offsets have no hardware "
            "readback, requested PLL units are uncalibrated, and 40 MS/s is a supplied replay rate."
        ),
    }
    output_path = output_dir / "scan-run.json"
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite {output_path}")
    run_receipt["receipt_file"] = _relative(output_path)
    output_path.write_text(json.dumps(run_receipt, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8", newline="\n")
    return run_receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-preregistration", type=Path,
                        help="write the reviewed plan to a new JSON path and exit")
    parser.add_argument("--preregistration", type=Path,
                        help="required preregistration JSON for a physical scan")
    parser.add_argument("--receiver-port", help="explicit rawburst receiver COM port")
    parser.add_argument("--source-port", help="explicit TX source COM port")
    parser.add_argument("--output-dir", type=Path,
                        help="new empty directory; existing captures are never overwritten")
    args = parser.parse_args()
    if args.write_preregistration is not None:
        try:
            plan = write_preregistration(args.write_preregistration)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(plan, indent=2, sort_keys=True))
        return 0
    if not args.preregistration or not args.receiver_port or not args.source_port or not args.output_dir:
        parser.error("physical scan requires --preregistration, --receiver-port, --source-port and --output-dir")
    try:
        run = run_scan(args.receiver_port, args.source_port, args.preregistration, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(run, indent=2, sort_keys=True))
    return 0 if run["result"] == "CAPTURES_COMPLETE_PENDING_ANALYSIS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
