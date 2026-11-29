"""Preregistered ASK-level versus controlled OOK gate-off CAP20 analysis."""

from __future__ import annotations

import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .rawburst import decode_cap20


MISSION = "SDR8266-RX-001"
EXPERIMENT = "RAWBURST-ASKLEVEL-CORRELATION-002"
BLOCK_COUNT = 12
SAMPLE_COUNT = 2048
SAMPLE_RATE_ASSUMPTION_HZ = 40_000_000
TX_OFFSET_UNITS = 6
RX_OFFSET_UNITS = 0
PAIR_ORDER_SEED = 82661130
STATES = ("ask63", "ask32", "ook_off_a", "ook_off_b")


def _sequence() -> list[dict[str, Any]]:
    import random

    rng = random.Random(PAIR_ORDER_SEED)
    rows: list[dict[str, Any]] = []
    index = 0
    for block in range(1, BLOCK_COUNT + 1):
        order = list(STATES)
        rng.shuffle(order)
        for position, state in enumerate(order, start=1):
            index += 1
            rows.append({
                "capture_index": index,
                "block_index": block,
                "position_in_block": position,
                "pair_id": f"{block:02d}",
                "state": state,
                "source_symbol_index": 1 if state == "ask32" else 0,
                "source_ask_code_expected": 32 if state == "ask32" else 63,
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
            "Compare ASK codes 32 and 63 with paired controlled OOK gate-off snapshots. "
            "Every capture uses an explicitly started source frame; the OOK gate-off "
            "control keeps the transmitter/receiver command path while removing the "
            "source tone during the bounded receiver snapshot."
        ),
        "devices": {
            "receiver": "Board B / COM24 / rawburst RX 0.1.1",
            "source": "Board A / COM21 / fixed TX 0.1.19 ASK-level frame",
        },
        "channel": 1,
        "center_frequency_hz_nominal": 2_412_000_000,
        "source_profile": {
            "firmware_version": "0.1.19",
            "mode": "fixed ASK-level frame profile 0, bytes 55 d3 01 a5 f5",
            "mark_symbol_index": 1,
            "space_symbol_index": 0,
            "mark_ask_code": 32,
            "space_ask_code": 63,
            "tone_gate": "enabled for both level codes",
            "control_mode": "fixed OOK frame, symbol 0, tone gate off, ASK code 63 read back",
            "source_pll_offset_units_requested": TX_OFFSET_UNITS,
            "receiver_pll_offset_units_requested": RX_OFFSET_UNITS,
            "apwr_code": 32,
            "calibrated_rf_power": False,
            "startup_radio_state": "off; explicit arm and start required",
            "stop": "TX STOP immediately after receiver DATA header; ESTOP on failure",
        },
        "sample_count": SAMPLE_COUNT,
        "sample_rate_hz_user_supplied": SAMPLE_RATE_ASSUMPTION_HZ,
        "sample_rate_is_physical_measurement": False,
        "balanced_block_count": BLOCK_COUNT,
        "condition_order_seed": PAIR_ORDER_SEED,
        "block_order": "Randomized order of ASK 63, ASK 32, and two controlled OOK gate-off captures within each block.",
        "sequence": _sequence(),
        "primary_metric": "per-capture raw complex RMS squared; paired ASK32 minus ASK63; OOK gate-off A/B absolute difference",
        "decision_rules": {
            "minimum_blocks": BLOCK_COUNT,
            "direction_consistency": "at least 10 of 12 nonzero ASK32-minus-ASK63 deltas have the same sign",
            "minimum_effect": "median absolute ASK delta exceeds 3 times the median absolute within-block OOK gate-off control-pair delta",
            "pass": "both direction_consistency and minimum_effect are satisfied",
            "otherwise": "INCONCLUSIVE; retain every block and all secondary metrics",
        },
        "scope": (
            "A passing result establishes only repeatable association between commanded/read-back ASK level "
            "and finite CAP20 code energy above controlled OOK gate-off variation. ASK codes and APWR are "
            "not calibrated power; requested PLL offsets and the supplied sample rate are uncalibrated. "
            "This does not qualify absolute RF amplitude, sensitivity, bandwidth, frequency accuracy, "
            "continuous reception or regulatory compliance."
        ),
    }


def validate_preregistration(plan: dict[str, Any]) -> None:
    if (plan.get("experiment") != EXPERIMENT or
            plan.get("claim_class") != "PREREGISTRATION" or
            plan.get("result") != "RECORDED_BEFORE_SCAN"):
        raise ValueError("not a preregistered ASK-level rawburst plan")
    expected = make_preregistration(plan.get("created_utc"))
    for key in ("purpose", "devices", "source_profile", "sample_count", "sample_rate_hz_user_supplied",
                "sample_rate_is_physical_measurement", "balanced_block_count", "condition_order_seed",
                "block_order", "sequence", "primary_metric", "decision_rules"):
        if plan.get(key) != expected[key]:
            raise ValueError(f"preregistration {key} differs from the fixed ASK-level plan")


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


def _portable(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _metrics(payload: bytes, sample_count: int) -> dict[str, float]:
    samples, _ = decode_cap20(payload, sample_count)
    centered = samples - np.mean(samples)
    return {
        "raw_rms_squared": float(np.mean(np.abs(samples) ** 2)),
        "centered_rms": float(np.sqrt(np.mean(np.abs(centered) ** 2))),
        "dc_magnitude": float(abs(np.mean(samples))),
    }


def analyze(plan: dict[str, Any], run: dict[str, Any], *, root: Path) -> dict[str, Any]:
    validate_preregistration(plan)
    if run.get("experiment") != EXPERIMENT or run.get("claim_class") != "PHYSICAL":
        raise ValueError("run receipt does not match the ASK-level physical experiment")
    if (run.get("result") != "CAPTURES_COMPLETE_PENDING_ANALYSIS" or
            run.get("source_radio_off_before_and_after") is not True):
        raise ValueError("run did not complete with verified source radio-off preflight and postflight")
    for label in ("source_initial_status", "source_final_status"):
        status = run.get(label)
        if (not isinstance(status, dict) or status.get("radio") != "off" or
                status.get("shutdown_checks_passed") is not True):
            raise ValueError(f"{label} is missing or does not verify radio-off status")
    scheduled = plan["sequence"]
    captures = run.get("sequence")
    if not isinstance(captures, list) or len(captures) != len(scheduled):
        raise ValueError("physical run capture count does not match preregistration")
    analyzed: list[dict[str, Any]] = []
    for expected, row in zip(scheduled, captures):
        for key in ("capture_index", "block_index", "pair_id", "state",
                    "source_symbol_index", "source_ask_code_expected"):
            if row.get(key) != expected[key]:
                raise ValueError(f"capture schedule mismatch at index {expected['capture_index']}: {key}")
        if row.get("capture_result") != "PASS":
            raise ValueError(f"capture {expected['capture_index']} failed transport/shutdown qualification")
        path = Path(str(row["capture_file"]))
        if not path.is_absolute():
            path = root / path
        sidecar = Path(str(row["capture_receipt_file"]))
        if not sidecar.is_absolute():
            sidecar = root / sidecar
        payload = path.read_bytes()
        receipt_bytes = sidecar.read_bytes()
        receipt = json.loads(receipt_bytes.decode("utf-8"))
        digest = hashlib.sha256(payload).hexdigest().upper()
        if digest != str(row.get("payload_sha256", "")).upper() or digest != str(receipt.get("payload_sha256", "")).upper():
            raise ValueError(f"capture {expected['capture_index']} payload hash mismatch")
        if receipt.get("result") != "PASS" or receipt.get("radio_state_after_capture") != "off":
            raise ValueError(f"capture {expected['capture_index']} sidecar failed receiver checks")
        metrics = _metrics(payload, int(plan["sample_count"]))
        source = receipt.get("source_control")
        guard = source.get("capture_gate_check") if isinstance(source, dict) else None
        finish = source.get("finish") if isinstance(source, dict) else None
        is_ask = expected["state"].startswith("ask")
        expected_mode = "fixed-ask-level-frame" if is_ask else "fixed-ook-frame"
        expected_gate = 1 if is_ask else 0
        if (not isinstance(guard, dict) or guard.get("pattern_mode") != expected_mode or
                guard.get("pattern_gate_expected") != expected_gate or
                guard.get("ask_code_readback") != expected["source_ask_code_expected"] or
                guard.get("expected_ask_code") != expected["source_ask_code_expected"] or
                not isinstance(finish, dict) or finish.get("shutdown_checks_passed") is not True or
                finish.get("pll_offset_center_restore_verified") is not True):
            raise ValueError(f"capture {expected['capture_index']} did not verify its source state and shutdown")
        analyzed.append({**expected, "payload_sha256": digest, **metrics})

    blocks: list[dict[str, Any]] = []
    for block_index in range(1, BLOCK_COUNT + 1):
        subset = [row for row in analyzed if row["block_index"] == block_index]
        by_state = {row["state"]: row for row in subset}
        if set(by_state) != set(STATES):
            raise ValueError(f"block {block_index} is missing a preregistered state")
        ask_delta = by_state["ask32"]["raw_rms_squared"] - by_state["ask63"]["raw_rms_squared"]
        control_delta = by_state["ook_off_b"]["raw_rms_squared"] - by_state["ook_off_a"]["raw_rms_squared"]
        blocks.append({
            "block_index": block_index,
            "ask32_minus_ask63_raw_rms_squared": ask_delta,
            "ook_off_b_minus_ook_off_a_raw_rms_squared": control_delta,
            "ask_delta_abs": abs(ask_delta),
            "control_delta_abs": abs(control_delta),
            "ask32_raw_rms_squared": by_state["ask32"]["raw_rms_squared"],
            "ask63_raw_rms_squared": by_state["ask63"]["raw_rms_squared"],
            "control_median_raw_rms_squared": statistics.median((
                by_state["ook_off_a"]["raw_rms_squared"],
                by_state["ook_off_b"]["raw_rms_squared"])),
        })
    deltas = [row["ask32_minus_ask63_raw_rms_squared"] for row in blocks]
    nonzero = [value for value in deltas if value != 0.0]
    positive = sum(value > 0.0 for value in nonzero)
    negative = sum(value < 0.0 for value in nonzero)
    direction_count = max(positive, negative)
    median_abs_ask = float(statistics.median(row["ask_delta_abs"] for row in blocks))
    median_abs_control = float(statistics.median(row["control_delta_abs"] for row in blocks))
    direction_pass = direction_count >= 10
    effect_pass = median_abs_ask > 3.0 * median_abs_control
    return {
        "mission": MISSION,
        "experiment": EXPERIMENT,
        "claim_class": "PHYSICAL_ANALYSIS",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "result": "PASS" if direction_pass and effect_pass else "INCONCLUSIVE",
        "capture_integrity_result": "PASS",
        "capture_count": len(analyzed),
        "blocks": blocks,
        "summary": {
            "ask32_minus_ask63_positive_blocks": positive,
            "ask32_minus_ask63_negative_blocks": negative,
            "nonzero_ask_delta_blocks": len(nonzero),
            "direction_consistency_count": direction_count,
            "direction_consistency_threshold": 10,
            "median_absolute_ask_delta": median_abs_ask,
            "median_absolute_control_delta": median_abs_control,
            "effect_ratio": (median_abs_ask / median_abs_control
                             if median_abs_control else None),
            "minimum_effect_ratio": 3.0,
            "direction_consistency_pass": direction_pass,
            "minimum_effect_pass": effect_pass,
            "interpretation": (
                "ASK code state is associated with finite CAP20 raw-code energy above the paired "
                "controlled OOK gate-off variation threshold. This does not establish calibrated RF amplitude."
                if direction_pass and effect_pass else
                "The preregistered ASK-level association threshold was not met; no source-linked "
                "rawburst level response is established."
            ),
        },
        "secondary_metrics": {
            "ask32_median_centered_rms": float(statistics.median(
                row["centered_rms"] for row in analyzed if row["state"] == "ask32")),
            "ask63_median_centered_rms": float(statistics.median(
                row["centered_rms"] for row in analyzed if row["state"] == "ask63")),
            "control_median_centered_rms": float(statistics.median(
                row["centered_rms"] for row in analyzed if row["state"].startswith("ook_off"))),
            "ask32_median_dc_magnitude": float(statistics.median(
                row["dc_magnitude"] for row in analyzed if row["state"] == "ask32")),
            "ask63_median_dc_magnitude": float(statistics.median(
                row["dc_magnitude"] for row in analyzed if row["state"] == "ask63")),
        },
        "captures": analyzed,
        "scope": plan["scope"],
    }
