#!/usr/bin/env python3
"""Validate and summarize the preregistered v4.20 physical matrix receipts."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from plan_v420_stride_rotation_matrix import MATRIX, derive_cell


ROOT = Path(__file__).resolve().parents[2]
RESULTS_ROOT = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-v420-stride-rotation"
PLAN_PATH = ROOT / "evidence/offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.json"
IMAGE_SHA256 = "75E8FF2A08A6A36FEFCE6C2FBD98F7A002868757C007B22910A07526DD40E6FE"
PROFILE = (
    "s3-quad-psram-copybench-4.20.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-control"
)
CAPABILITY = (
    "COPYBENCH_V4200_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_"
    "ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_"
    "DESTINATION_ROTATE3_RUNTIME_STRIDE_ROTATION_1084_1085_CONTROL"
)
EXPECTED_ACK = "DSTMAP_V420"
ALLOCATION_BYTES = 1_192_443
BASELINE_PROFILE = "esp-sdr-iqtel2-quad-psram-0.1.0.bin"


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"expected an object in {path}")
    return value


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _address(value: str) -> int:
    return int(value, 16)


def _radio_off(value: Any) -> bool:
    return isinstance(value, str) and "radio=off" in value and "wifi_started=0" in value


def summarize_cell(plan_cell: dict[str, Any], directory: Path) -> dict[str, Any]:
    run_path = directory / "copy-benchmark.json"
    flash_path = directory / "flash-copybench-S3-B.json"
    restore_path = directory / "restore-S3-B-baseline.json"
    build_path = directory / "build-receipt.json"
    run = _read_json(run_path)
    flash = _read_json(flash_path)
    restore = _read_json(restore_path)
    build = _read_json(build_path)

    shift, stride, pre_rotation = (
        int(plan_cell["shift"]), int(plan_cell["stride"]), int(plan_cell["pre_rotation"])
    )
    label = plan_cell["cell"]
    expected_name = (
        f"v4.20.0-S3-B-shift{shift}-stride{stride}-pre{pre_rotation}-RX-TX"
    )
    if directory.name != expected_name:
        raise ValueError(f"{label}: expected evidence directory {expected_name}, got {directory.name}")

    expected_ack = f"DSTMAP OK shift={shift} stride={stride} pre_rotation={pre_rotation}"
    if run.get("board_id") != "S3-B" or run.get("runtime_destination_map_ack") != expected_ack:
        raise ValueError(f"{label}: board identity or exact atomic DSTMAP acknowledgement mismatch")
    if run.get("image_sha256", "").upper() != IMAGE_SHA256:
        raise ValueError(f"{label}: run image hash does not match the qualified v4.20 artifact")
    if build.get("profile") != PROFILE or build.get("sha256", "").upper() != IMAGE_SHA256:
        raise ValueError(f"{label}: build receipt does not identify the qualified v4.20 profile/image")
    if build.get("radio_initialization") != "absent" or build.get("target") != "esp32s3":
        raise ValueError(f"{label}: build receipt does not scope the radio-off ESP32-S3 image")
    if int(build.get("bytes", -1)) != int(flash.get("image_bytes", -2)):
        raise ValueError(f"{label}: flashed image size differs from the build receipt")
    if flash.get("result") != "PASS" or flash.get("app_write_verified") is not True:
        raise ValueError(f"{label}: app-only candidate installation did not verify")
    if not isinstance(flash.get("caps_reply"), str) or CAPABILITY not in flash["caps_reply"] or EXPECTED_ACK not in flash["caps_reply"]:
        raise ValueError(f"{label}: flashed firmware did not report the v4.20 mapping capability")
    if not _radio_off(flash.get("safeinfo_reply")):
        raise ValueError(f"{label}: candidate startup did not report radio-off SAFEINFO")
    if restore.get("result") != "PASS" or restore.get("post_flash_status_verified") is not True:
        raise ValueError(f"{label}: IQTEL2 baseline restoration was not verified")
    if restore.get("image") != BASELINE_PROFILE or not _radio_off(restore.get("safeinfo_reply")):
        raise ValueError(f"{label}: restoration receipt does not identify the radio-off IQTEL2 baseline")
    if not _radio_off(run.get("safeinfo_before")) or not _radio_off(run.get("safeinfo_after")):
        raise ValueError(f"{label}: benchmark SAFEINFO does not show radio-off before and after")

    setup = run.get("setup")
    if not isinstance(setup, dict):
        raise ValueError(f"{label}: setup receipt is absent")
    if int(setup.get("destination_allocation_bytes", -1)) != ALLOCATION_BYTES:
        raise ValueError(f"{label}: fixed destination allocation changed")
    if int(setup.get("destination_stride_bytes", -1)) != stride:
        raise ValueError(f"{label}: setup stride differs from selected tuple")
    if int(setup.get("destination_base_shift_bytes", -1)) != shift:
        raise ValueError(f"{label}: setup shift differs from selected tuple")
    if int(setup.get("pre_boundary_destination_rotation", -1)) != pre_rotation:
        raise ValueError(f"{label}: setup pre-boundary rotation differs from selected tuple")
    if setup.get("reset_sequence_order") != "RX-TX" or int(setup.get("reset_interval_operations", -1)) != 5920:
        raise ValueError(f"{label}: reset order or mapped operation count differs from the registered plan")

    trials = run.get("trials")
    if not isinstance(trials, list):
        raise ValueError(f"{label}: trial records are absent")
    trial0 = next((item for item in trials if int(item.get("trial", -1)) == 0), None)
    if trial0 is None or trial0.get("result") != "PASS" or int(trial0.get("operations", -1)) != 1099:
        raise ValueError(f"{label}: historical trial-0 baseline did not pass 1,099 operations")
    if int(trial0.get("destination_stride_bytes", -1)) != 1084 or int(trial0.get("destination_base_shift_bytes", -1)) != 0:
        raise ValueError(f"{label}: trial-0 geometry no longer matches the 1084-byte zero-shift baseline")

    planned_window = []
    mapped_base_address = _address(str(setup["mapped_trial_1_destination_base_address"]))
    for row in plan_cell["primary_window"]:
        planned_window.append(
            {
                "operation": int(row["operation"]),
                "slot": int(row["slot"]),
                "destination_offset_bytes": int(row["destination_offset_from_mapped_base"]),
                "destination_address": f"0x{mapped_base_address + int(row['destination_offset_from_mapped_base']):08X}",
                "destination_phase_mod32": int(row["destination_phase_mod32"]),
                "transfer_bytes": int(row["transfer_bytes"]),
            }
        )

    timeout = run.get("dma_timeout_record")
    trial1 = next((item for item in trials if int(item.get("trial", -1)) == 1), None)
    reset_records = run.get("boundary_reset_records", [])
    if not isinstance(reset_records, list):
        raise ValueError(f"{label}: boundary reset records are malformed")
    if timeout is not None:
        if reset_records:
            raise ValueError(f"{label}: timed-out run unexpectedly records a boundary reset")
        if run.get("result") != "INCONCLUSIVE" or run.get("copy_integrity_result") != "INCONCLUSIVE":
            raise ValueError(f"{label}: timeout was not retained as INCONCLUSIVE")
        op = int(timeout["operation_index"])
        planned = next((row for row in planned_window if row["operation"] == op), None)
        if planned is None:
            raise ValueError(f"{label}: timeout operation is outside the preregistered primary window")
        if timeout.get("dst_address", "").upper() != planned["destination_address"].upper():
            raise ValueError(f"{label}: timeout address does not match the preregistered mapping")
        if int(timeout.get("dst_phase_mod32", -1)) != planned["destination_phase_mod32"]:
            raise ValueError(f"{label}: timeout phase does not match the preregistered primary window")
        disposition = "INCONCLUSIVE"
        mapped_result: dict[str, Any] = {
            "completion": "DMA completion timeout",
            "operation": op,
            "destination_slot": int(timeout["destination_slot"]),
            "destination_offset_bytes": int(timeout["dst_offset"]),
            "destination_address": timeout["dst_address"],
            "destination_phase_mod32": int(timeout["dst_phase_mod32"]),
            "rx_normal_eof_count": int(timeout["gdma_snapshot"]["rx_normal_eof_count"]),
            "tx_eof_count": int(timeout["gdma_snapshot"]["tx_eof_count"]),
            "extmem_reject_raw": timeout["gdma_snapshot"]["extmem_reject_raw"],
            "extmem_reject_status": timeout["gdma_snapshot"]["extmem_reject_status"],
            "copy_integrity": "INCONCLUSIVE",
            "boundary_resets_executed": [],
        }
    else:
        if trial1 is None or run.get("result") != "PASS" or run.get("copy_integrity_result") != "PASS":
            raise ValueError(f"{label}: complete mapped trial lacks a PASS result")
        if int(trial1.get("operations", -1)) != 5920 or trial1.get("result") != "PASS":
            raise ValueError(f"{label}: mapped trial did not complete all 5,920 operations")
        if trial1.get("actual_crc32") != trial1.get("expected_crc32") or not trial1.get("guards_ok") or int(trial1.get("data_errors", -1)) != 0:
            raise ValueError(f"{label}: mapped payload CRC or canary verification failed")
        canaries = run.get("boundary_internal_canaries", [])
        if len(canaries) != 1 or canaries[0].get("result") != "PASS":
            raise ValueError(f"{label}: boundary internal-SRAM canary did not pass")
        if len(reset_records) != 2 or [item.get("selected_reset_channel") for item in reset_records] != ["RX", "TX"]:
            raise ValueError(f"{label}: completed epoch did not record the RX-then-TX selective resets")
        if any(item.get("result") != "PASS" or int(item.get("reset_error", -1)) != 0 or item.get("radio_initialized") is not False for item in reset_records):
            raise ValueError(f"{label}: an executed selective-reset receipt failed or reported radio initialization")
        if run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED":
            raise ValueError(f"{label}: completed mapped epoch has an unexpected outcome classification")
        disposition = "PASS"
        mapped_result = {
            "completion": "full mapped epoch",
            "operations": int(trial1["operations"]),
            "logical_span_bytes": int(trial1["logical_destination_span_bytes"]),
            "destination_guard_offset_bytes": int(trial1["destination_guard_offset_bytes"]),
            "expected_crc32": trial1["expected_crc32"],
            "actual_crc32": trial1["actual_crc32"],
            "guards_ok": bool(trial1["guards_ok"]),
            "data_errors": int(trial1["data_errors"]),
            "internal_canary": "PASS",
            "boundary_resets_executed": [item["selected_reset_channel"] for item in reset_records],
        }

    return {
        "cell": label,
        "tuple": {"shift_bytes": shift, "stride_bytes": stride, "pre_boundary_rotation": pre_rotation},
        "target_phase_window": planned_window,
        "setup": {
            "mapped_destination_base_address": setup["mapped_trial_1_destination_base_address"],
            "mapped_destination_base_phase_mod32": int(setup["mapped_trial_1_destination_base_phase_mod32"]),
            "logical_span_bytes": int(setup["mapped_trial1_logical_destination_span_bytes"]),
            "fixed_allocation_bytes": int(setup["destination_allocation_bytes"]),
            "reset_order": setup["reset_sequence_order"],
            "reset_boundaries": [int(value) for value in setup["global_boundary_attempts"]],
        },
        "disposition": disposition,
        "experiment_outcome": run.get("experiment_outcome"),
        "trial0": {"result": trial0["result"], "operations": int(trial0["operations"]), "stride_bytes": 1084},
        "mapped_trial": mapped_result,
        "flash_install": "PASS",
        "radio_off_before_and_after": True,
        "baseline_restoration": "PASS",
        "image_sha256": IMAGE_SHA256,
        "evidence": {
            "directory": _relative(directory),
            "benchmark_receipt": _relative(run_path),
            "uart_log": _relative(directory / "copy-benchmark.uart.jsonl"),
            "flash_receipt": _relative(flash_path),
            "restore_receipt": _relative(restore_path),
        },
    }


def collect() -> dict[str, Any]:
    plan = _read_json(PLAN_PATH)
    if plan.get("schema") != "sdr8266.s3-v420-stride-rotation-plan.v1" or plan.get("errors"):
        raise ValueError("the offline v4.20 plan is invalid or has an unexpected schema")
    cells = []
    for raw in MATRIX:
        plan_cell = derive_cell(raw)
        directory = RESULTS_ROOT / (
            f"v4.20.0-S3-B-shift{raw['shift']}-stride{raw['stride']}-pre{raw['pre_rotation']}-RX-TX"
        )
        cells.append(summarize_cell(plan_cell, directory))

    counts = {key: sum(cell["disposition"] == key for cell in cells) for key in ("PASS", "FAIL", "INCONCLUSIVE")}
    if len(cells) != 6 or sum(counts.values()) != 6:
        raise ValueError("the complete six-cell matrix is not present")
    return {
        "schema": "sdr8266.s3-v420-stride-rotation-physical-summary.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "evidence_scope": "physical S3-B GDMA/PSRAM copy experiment; no RF acquisition or transmission",
        "board": {"id": "S3-B", "chip": "ESP32-S3", "port": "COM27", "flash_bytes": 4_194_304, "psram_bytes_reported": 2_097_152},
        "firmware": {
            "profile": PROFILE,
            "sha256": IMAGE_SHA256,
            "bytes": 252_032,
            "idf_commit": "b774170ff46c393eeb5e495ea37936038d3f4f4f",
            "radio_initialization": "absent",
            "fixed_destination_allocation_bytes": ALLOCATION_BYTES,
        },
        "summary": counts,
        "cells": cells,
        "interpretation": [
            "The v4.19-equivalent +84/1084/0 anchor timed out at the preregistered phase-28 operation 652. Payload integrity is INCONCLUSIVE because the mapped epoch did not complete.",
            "The matched +87/1084/0 phase-31 anchor and all four 1085-byte stride cells completed the full mapped epoch with CRC, guard, and internal-canary checks passing.",
            "Phase 28 alone is insufficient to explain this single timeout: registered 1085-byte layouts also reached phase 28 at operation 652 or 653 and passed. The stride, slot rotation, and absolute address sequence changed together, so this does not isolate a causal mechanism.",
            "All six cells used the same radio-off image, allocation, and configured RX-TX schedule. The +84/1084/0 timeout stopped before the first scheduled boundary reset, so it executed no reset; the other five cells completed the RX-then-TX resets and canary. Every installation and restoration receipt verified radio-off status.",
            "The RX/TX diagnostic instrumentation adds callbacks and register snapshots and may perturb timing; this matrix is scoped to the instrumented profile and one execution per tuple.",
        ],
        "limitations": [
            "One physical execution per tuple; no repeatability estimate.",
            "No calibrated RF measurement, receiver acquisition, custom transmission, or radio-link evidence is part of this PSRAM copy experiment.",
            "A DMA completion timeout remains INCONCLUSIVE; partial execution is not promoted to a content-integrity failure or pass.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# v4.20 runtime stride/rotation physical matrix",
        "",
        f"Generated {report['created_utc']} from the six raw UART/benchmark and flash/restore receipts.",
        "",
        f"- Board: {report['board']['id']} ({report['board']['chip']}, {report['board']['port']}); reported flash {report['board']['flash_bytes']:,} B and PSRAM {report['board']['psram_bytes_reported']:,} B.",
        f"- Firmware: `{report['firmware']['profile']}`, SHA-256 `{report['firmware']['sha256']}`, {report['firmware']['bytes']:,} B; IDF `{report['firmware']['idf_commit']}`.",
        f"- Fixed destination allocation: {report['firmware']['fixed_destination_allocation_bytes']:,} B; startup radio initialization absent.",
        f"- Dispositions: {report['summary']['PASS']} PASS, {report['summary']['INCONCLUSIVE']} INCONCLUSIVE, {report['summary']['FAIL']} FAIL.",
        "",
        "| Cell | Shift/stride/pre-rotation | Planned phase at op 652 → 653 | Full mapped base | Disposition | Mapped result |",
        "|---|---:|---:|---|---|---|",
    ]
    for cell in report["cells"]:
        phases = {item["operation"]: item["destination_phase_mod32"] for item in cell["target_phase_window"]}
        selected = cell["tuple"]
        mapped = cell["mapped_trial"]
        result = f"timeout op {mapped['operation']} / phase {mapped['destination_phase_mod32']}" if cell["disposition"] == "INCONCLUSIVE" else f"PASS, {mapped['operations']:,} ops, CRC {mapped['actual_crc32']}"
        lines.append(
            f"| {cell['cell']} | +{selected['shift_bytes']} / {selected['stride_bytes']} / {selected['pre_boundary_rotation']} | {phases[652]} → {phases[653]} | `{cell['setup']['mapped_destination_base_address']}` | **{cell['disposition']}** | {result} |"
        )
    lines.extend(["", "## Interpretation", ""])
    lines.extend(f"- {item}" for item in report["interpretation"])
    lines.extend(["", "## Evidence files", ""])
    for cell in report["cells"]:
        lines.append(f"### {cell['cell']}")
        lines.append("")
        lines.append(f"- Disposition: **{cell['disposition']}**; trial 0 {cell['trial0']['result']} ({cell['trial0']['operations']:,} operations).")
        evidence_dir = Path(cell["evidence"]["directory"]).name
        for key, label in (
            ("benchmark_receipt", "Benchmark"),
            ("uart_log", "UART"),
            ("flash_receipt", "Flash"),
            ("restore_receipt", "Restore"),
        ):
            filename = Path(cell["evidence"][key]).name
            lines.append(f"- {label}: [{filename}]({evidence_dir}/{filename})")
        lines.append("")
    lines.extend(["## Limitations", ""])
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=RESULTS_ROOT)
    args = parser.parse_args()
    report = collect()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "v420-matrix-summary.json"
    markdown_path = args.output_dir / "v420-matrix-summary.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"json": _relative(json_path), "markdown": _relative(markdown_path), "summary": report["summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
