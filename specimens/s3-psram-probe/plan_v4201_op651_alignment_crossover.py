#!/usr/bin/env python3
"""Preregister a one-byte op-651 address crossover with op 652 held fixed."""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
COMPARISON_PATH = ROOT / "specimens/s3-psram-probe/compare_v4201_transaction_geometry.py"
OUTPUT_DIR = ROOT / "evidence/offline"


def load_comparison_module():
    spec = importlib.util.spec_from_file_location("v4201_geometry_comparison", COMPARISON_PATH)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load the retained v4.20.1 geometry comparison")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def split_geometry(address: int, length: int = 1052, cache_line: int = 32) -> list[int]:
    head = (-address) % cache_line
    tail = (address + length) % cache_line
    if head >= length or tail >= length:
        return [length, 0, 0]
    return [head, length - head - tail, tail]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def derive() -> dict[str, Any]:
    measured = load_comparison_module().collect()
    cells = measured["cells"]
    arms = []
    for label, bias, expected_before, expected_after in (
        ("timeout_anchor", -1, [0, 1024, 28], [1, 1024, 27]),
        ("phase28_pass_control", 1, [1, 1024, 27], [0, 1024, 28]),
    ):
        cell = cells[label]
        sequence = cell["operations_651_652"]
        predecessor = sequence[0]
        target = sequence[1]
        predecessor_address = int(predecessor["destination_addr"], 0)
        target_address = int(target["destination_addr"], 0)
        before_split = split_geometry(predecessor_address)
        shifted_address = predecessor_address + bias
        after_split = split_geometry(shifted_address)
        separation = target_address - shifted_address
        gap = separation - 1052
        require(before_split == expected_before,
                f"unexpected source-derived operation-651 split in {label}: {before_split}")
        require(after_split == expected_after,
                f"one-byte crossover did not produce the expected split in {label}: {after_split}")
        require(target["destination_phase_mod32"] == 28,
                f"{label} operation 652 is not the measured phase-28 target")
        require(separation > 0 and gap >= 0,
                f"{label} one-byte intervention overlaps the next 1,052-byte transfer")
        arms.append({
            "cell": label,
            "tuple": cell["tuple"],
            "prior_disposition": cell["result"],
            "intervention": {
                "operation_index": 651,
                "destination_address_bias_bytes": bias,
                "before": {
                    "address": predecessor["destination_addr"],
                    "phase_mod32": predecessor["destination_phase_mod32"],
                    "rx_head_body_tail_bytes": before_split,
                },
                "after": {
                    "address": f"0x{shifted_address:08X}",
                    "phase_mod32": shifted_address % 32,
                    "rx_head_body_tail_bytes": after_split,
                },
                "target_operation_652": {
                    "address": target["destination_addr"],
                    "phase_mod32": target["destination_phase_mod32"],
                    "preserved": True,
                    "measured_rx_head_body_tail_bytes": cell["geometry"]["rx_head_length"],
                },
                "distance_to_target_bytes": separation,
                "intervening_gap_bytes": gap,
            },
        })

    # Correct the displayed target shape, which is a three-field vector.
    for arm in arms:
        geometry = cells[arm["cell"]]["geometry"]
        arm["intervention"]["target_operation_652"]["measured_rx_head_body_tail_bytes"] = [
            geometry["rx_head_length"], geometry["rx_body_length"], geometry["rx_tail_length"]
        ]

    require(arms[0]["intervention"]["target_operation_652"]["address"] != "",
            "missing timeout target address")
    require(arms[1]["intervention"]["target_operation_652"]["address"] != "",
            "missing pass-control target address")
    return {
        "schema": "sdr8266.s3-v4201-op651-alignment-crossover-plan.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "scope": "offline preregistration derived from the accepted S3-B v4.20.1 same-image pair; no new hardware access",
        "source_receipt": "evidence/offline/s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.json",
        "radio_initialization": "absent",
        "physical_candidate": "S3-B / COM27",
        "design": {
            "change": "bias only mapped operation 651's destination address by one byte; keep operation 652 at its previously measured absolute address",
            "transfer_bytes": 1052,
            "cache_line_bytes": 32,
            "expected_effect": "cross the immediate predecessor's RX split between 0/1024/28 and 1/1024/27 while preserving the operation-652 4/1024/24 split and phase 28",
            "required_firmware_behavior": "operator-set, fail-closed predecessor bias accepted only for the exact preregistered cells; emit acknowledged effective op-651 and op-652 addresses; do not initialize radio",
            "integrity_scope": "If operation 652 times out, mapped-copy integrity remains INCONCLUSIVE. If it completes, report the exact completed prefix and its content checks separately from a full 5,920-operation PASS.",
        },
        "arms": arms,
        "interpretation_limits": [
            "Operation-651 baseline addresses and splits are source-derived from the acknowledged base and mapping; the operation-652 geometry is physically captured.",
            "A matching timeout or completion after changing operation 651 would test immediate predecessor sensitivity, but would not by itself isolate cache, allocator, GDMA, PSRAM, or silicon mechanism.",
            "The candidate image must validate the override and target addresses before any physical run and restore the qualified IQTEL2 application with SAFEINFO radio=off after every arm.",
        ],
    }


def render(plan: dict[str, Any]) -> str:
    lines = [
        "# v4.20.1 operation-651 alignment crossover plan",
        "",
        "Offline preregistration from accepted physical receipts; no board was accessed.",
        "",
        "The same-image comparison physically measured operation 652 at phase 28 with the same 4/1,024/24-byte RX split in both a PASS and a timeout. Its acknowledged mapping predicts different RX geometry for operation 651. This plan changes only operation 651's destination address by one byte while holding that arm's operation-652 address fixed.",
        "",
        "| Cell | Prior outcome | Op 651 before → after | Bias | Op 652 address / phase / measured split | Gap before op 652 |",
        "|---|---|---|---:|---|---:|",
    ]
    for arm in plan["arms"]:
        intervention = arm["intervention"]
        before = intervention["before"]
        after = intervention["after"]
        target = intervention["target_operation_652"]
        lines.append(
            f"| {arm['cell']} | {arm['prior_disposition']} | phase {before['phase_mod32']} {before['rx_head_body_tail_bytes']} → phase {after['phase_mod32']} {after['rx_head_body_tail_bytes']} | {intervention['destination_address_bias_bytes']:+d} B | `{target['address']}` / {target['phase_mod32']} / {target['measured_rx_head_body_tail_bytes']} | {intervention['intervening_gap_bytes']} B |"
        )
    lines.extend([
        "",
        "Both target addresses and their phase-28 geometry remain fixed within each cell. The shifted predecessor and target transfers remain non-overlapping. This is an offline design calculation, not a physical result.",
        "",
        "## Admission and reporting",
        "",
        "Build a distinct, radio-off firmware identity with an explicit operator command for the predecessor bias. Before any flash/run, host and firmware must acknowledge the exact tuple, bias, operation-651 address, operation-652 address, allocation bounds, and resulting split. Reject unsupported combinations before DMA submission.",
        "",
        "Run bias-zero control and the one-byte crossover for each tuple on S3-B / COM27; install app-only and restore IQTEL2 app-only after each arm. A timeout at operation 652 stays INCONCLUSIVE for copy integrity. If the target completes, report the completed prefix with its content checks and do not label it a complete 5,920-operation epoch unless the full epoch and guards actually pass.",
        "",
        "## Limits",
        "",
    ])
    lines.extend(f"- {item}" for item in plan["interpretation_limits"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    plan = derive()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / "s3-psram-copybench-20261203-v4201-op651-alignment-crossover-plan.json"
    markdown_path = OUTPUT_DIR / "s3-psram-copybench-20261203-v4201-op651-alignment-crossover-plan.md"
    json_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render(plan), encoding="utf-8")
    print(json.dumps({"json": json_path.relative_to(ROOT).as_posix(),
                      "markdown": markdown_path.relative_to(ROOT).as_posix(),
                      "arms": len(plan["arms"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
