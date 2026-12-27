#!/usr/bin/env python3
"""Compare retained operation-652 GDMA timeout snapshots across v4.20/v4.21."""

from __future__ import annotations

import json
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = ROOT / "evidence/physical/auxiliary"
INPUTS = (
    EVIDENCE_ROOT / "s3-psram-copybench-v420-repeatability-20261203/arm-01/v4.20.0-S3-B-shift84-stride1084-pre0-RX-TX/copy-benchmark.json",
    EVIDENCE_ROOT / "s3-psram-copybench-v420-repeatability-20261203/arm-04/v4.20.0-S3-B-shift84-stride1084-pre0-RX-TX/copy-benchmark.json",
    EVIDENCE_ROOT / "s3-psram-copybench-v420-stride-rotation/v4.20.0-S3-B-shift84-stride1084-pre0-RX-TX/copy-benchmark.json",
    EVIDENCE_ROOT / "s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v4.21.0-S3-B-shift84-stride1084-pre0-RX-TX/copy-benchmark.json",
    EVIDENCE_ROOT / "s3-psram-copybench-v421-phase-preserving-rotation/attempt02/v4.21.0-S3-B-shift84-stride1084-pre8-RX-TX/copy-benchmark.json",
)
OUTPUT_DIR = EVIDENCE_ROOT / "s3-psram-copybench-v421-phase-preserving-rotation/attempt02"


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read benchmark receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def collect() -> dict[str, Any]:
    rows = []
    snapshots = []
    for path in INPUTS:
        run = _read(path)
        timeout = run.get("dma_timeout_record")
        if run.get("board_id") != "S3-B" or not isinstance(timeout, dict):
            raise ValueError(f"expected an S3-B timeout receipt at {path}")
        if timeout.get("stage") != "dma_completion_timeout" or int(timeout.get("operation_index", -1)) != 652:
            raise ValueError(f"expected the operation-652 DMA completion timeout at {path}")
        if timeout.get("radio_initialized") is not False:
            raise ValueError(f"timeout receipt does not explicitly show radio disabled at {path}")
        gdma = timeout.get("gdma_snapshot")
        if not isinstance(gdma, dict) or int(gdma.get("snapshot_error", -1)) != 0:
            raise ValueError(f"timeout receipt has no valid GDMA snapshot at {path}")
        setup = run.get("setup", {})
        reset_records = run.get("boundary_reset_records", [])
        if reset_records:
            raise ValueError(f"operation-652 timeout unexpectedly has reset records at {path}")
        snapshots.append(gdma)
        if "arm-01" in path.as_posix():
            label = "v4.20 repeatability arm 01"
        elif "arm-04" in path.as_posix():
            label = "v4.20 repeatability arm 04"
        elif "v420-stride-rotation" in path.as_posix():
            label = "v4.20 stride matrix"
        elif int(setup.get("pre_boundary_destination_rotation", -1)) == 0:
            label = "v4.21 rotation 0"
        else:
            label = "v4.21 rotation 8"
        rows.append({
            "label": label,
            "profile": run.get("firmware_info", {}).get("profile"),
            "evidence": _rel(path),
            "destination_stride_bytes": int(setup.get("destination_stride_bytes", -1)),
            "destination_base_shift_bytes": int(setup.get("destination_base_shift_bytes", -1)),
            "pre_boundary_rotation": int(setup.get("pre_boundary_destination_rotation", -1)),
            "operation": int(timeout["operation_index"]),
            "destination_slot": int(timeout["destination_slot"]),
            "destination_offset_bytes": int(timeout["dst_offset"]),
            "destination_address": timeout["dst_address"],
            "destination_phase_mod32": int(timeout["dst_phase_mod32"]),
            "callbacks": int(timeout["application_callbacks"]),
            "starts": {
                "rx": int(gdma["rx_start_attempt_count"]),
                "tx": int(gdma["tx_start_attempt_count"]),
            },
            "completed_eof_callbacks": {
                "rx": int(gdma["rx_normal_eof_count"]),
                "tx": int(gdma["tx_eof_count"]),
            },
            "boundary_reset_records": len(reset_records),
        })

    baseline = snapshots[0]
    differences = [
        {key: {"first": baseline.get(key), "this": snapshot.get(key)}
         for key in sorted(set(baseline) | set(snapshot))
         if baseline.get(key) != snapshot.get(key)}
        for snapshot in snapshots[1:]
    ]
    if any(differences):
        raise ValueError("retained operation-652 GDMA snapshots are not identical")

    expected_counts = (1751, 1751, 1752, 1752)
    for row in rows:
        if row["callbacks"] != expected_counts[0] or row["starts"]["rx"] != expected_counts[2] or row["starts"]["tx"] != expected_counts[3]:
            raise ValueError("timeout callback/start counters differ from the established retained pattern")
        if row["completed_eof_callbacks"] != {"rx": expected_counts[0], "tx": expected_counts[1]}:
            raise ValueError("timeout EOF counts differ from the established retained pattern")

    raw_rx = int(str(baseline["rx_pending_raw_intr_status"]), 0)
    raw_tx = int(str(baseline["tx_pending_raw_intr_status"]), 0)
    report = {
        "schema": "sdr8266.s3-gdma-timeout-snapshot-comparison.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "scope": "offline comparison of retained radio-off S3-B GDMA timeout receipts; no new hardware execution",
        "records": rows,
        "all_gdma_snapshot_fields_identical": True,
        "common_snapshot": baseline,
        "decoded_state": {
            "async_memcpy_fsm": "RUN (numeric 3 in the pinned source enum)",
            "rx_pending_raw_bits": ["RX_DONE", "RX_WATER_MARK"] if raw_rx == 0x21 else [],
            "tx_pending_raw_bits": ["TX_DONE", "TX_TOTAL_EOF"] if raw_tx == 0x09 else [],
            "enabled_rx_pending_status": int(baseline.get("rx_pending_masked_intr_status", -1)),
            "enabled_tx_pending_status": int(baseline.get("tx_pending_masked_intr_status", -1)),
            "rx_descriptor_fsm": "working / not parked" if int(baseline.get("rx_link_parked", -1)) == 0 else "parked",
            "tx_descriptor_fsm": "parked" if int(baseline.get("tx_link_parked", -1)) == 1 else "working / not parked",
            "external_memory_rejection": {
                "raw": baseline.get("extmem_reject_raw"),
                "status": baseline.get("extmem_reject_status"),
                "address": baseline.get("extmem_reject_address"),
            },
        },
        "interpretation": [
            "All five retained timeout records show 1,752 RX/TX start attempts but only 1,751 RX normal-EOF callbacks, 1,751 TX-EOF callbacks, and 1,751 application callbacks; start APIs report no failures.",
            "The timeout snapshots are identical field for field, including when v4.21 rotation 8 moves the destination address by 8,672 bytes. This is a repeatable endpoint state in the retained S3-B runs, not evidence of the initiating cause.",
            "The pinned FSM enum maps numeric state 3 to RUN. The snapshot has no RX descriptor errors, TX descriptor errors, or extmem rejection. Raw RX 0x21 and TX 0x09 correspond to the source-defined DONE/watermark and DONE/total-EOF bits; neither includes the enabled RX success-EOF or TX EOF bit, and the masked pending statuses are zero.",
            "At the diagnostic read, RX's descriptor FSM is not parked while TX's is parked. Since the registers are sampled after the timeout and are not a frozen hardware capture, treat this as evidence of an incomplete transfer endpoint and directional skew, not a proof of the exact stuck transaction stage.",
            "The v4.21 +84 arms stopped at operation 652 before the first scheduled boundary reset at global start attempt 1755; they contain no reset records. The +87 arms are the v4.21 cells that actually execute and verify the RX-then-TX resets.",
        ],
        "next_experiment_lead": "Add passive software-side per-operation accounting of RX cache-alignment split buffers and mounted descriptor geometry around the planned operation-652 region. Preserve existing IRQ and register-read timing; do not read or mutate live descriptor/register state in the critical path. Use the derived geometry to pre-register only a minimal address/phase discriminator if the records show a concrete candidate.",
    }
    return report


def render(report: dict[str, Any]) -> str:
    lines = [
        "# v4.20/v4.21 repeated GDMA timeout snapshot comparison",
        "",
        f"Generated {report['created_utc']} from five preserved S3-B operation-652 timeout receipts. No new board run was performed.",
        "",
        "| Receipt | Shift / pre-rotation | Destination address | Phase | Starts RX/TX | RX/TX EOF callbacks | App callbacks |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in report["records"]:
        relative = os.path.relpath(ROOT / row["evidence"], OUTPUT_DIR).replace(os.sep, "/")
        lines.append(
            f"| [{row['label']}]({relative}) | +{row['destination_base_shift_bytes']} / {row['pre_boundary_rotation']} | "
            f"`{row['destination_address']}` | {row['destination_phase_mod32']} | "
            f"{row['starts']['rx']}/{row['starts']['tx']} | "
            f"{row['completed_eof_callbacks']['rx']}/{row['completed_eof_callbacks']['tx']} | {row['callbacks']} |"
        )
    lines.extend(["", "## Common snapshot observations", ""])
    state = report["decoded_state"]
    lines.extend([
        f"- Async memcpy FSM: **{state['async_memcpy_fsm']}**.",
        f"- Raw pending flags: RX {', '.join(state['rx_pending_raw_bits'])} (`0x{int(report['common_snapshot']['rx_pending_raw_intr_status']):02X}`); TX {', '.join(state['tx_pending_raw_bits'])} (`0x{int(report['common_snapshot']['tx_pending_raw_intr_status']):02X}`).",
        f"- Enabled pending status: RX `{state['enabled_rx_pending_status']}`, TX `{state['enabled_tx_pending_status']}`.",
        f"- Descriptor FSMs at diagnostic read: RX {state['rx_descriptor_fsm']}; TX {state['tx_descriptor_fsm']}.",
        f"- Descriptor errors: RX `{report['common_snapshot']['rx_descriptor_error_count']}`, TX `{report['common_snapshot']['tx_descriptor_error_count']}`; extmem rejection raw/status `{state['external_memory_rejection']['raw']}`/`{state['external_memory_rejection']['status']}`.",
        "- The complete snapshot dictionaries are identical across all five receipts.",
        "",
        "## Interpretation limits",
        "",
    ])
    lines.extend(f"- {item}" for item in report["interpretation"])
    lines.extend(["", "## Next investigation", "", report["next_experiment_lead"], ""])
    return "\n".join(lines)


def main() -> int:
    report = collect()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / "v420-v421-timeout-snapshot-comparison.json"
    markdown_path = OUTPUT_DIR / "v420-v421-timeout-snapshot-comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render(report), encoding="utf-8")
    print(json.dumps({"json": _rel(json_path), "markdown": _rel(markdown_path), "identical": report["all_gdma_snapshot_fields_identical"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
