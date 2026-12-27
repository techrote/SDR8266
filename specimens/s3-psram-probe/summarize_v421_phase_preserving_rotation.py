#!/usr/bin/env python3
"""Validate and summarize the v4.21 phase-preserving rotation experiment."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from plan_v421_phase_preserving_rotation import derive_cell


ROOT = Path(__file__).resolve().parents[2]
RESULTS_ROOT = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-v421-phase-preserving-rotation/attempt02"
PLAN_PATH = ROOT / "evidence/offline/s3-psram-copybench-20261203-v421-phase-preserving-rotation-plan.json"
IMAGE_SHA256 = "ACB6A8B8CA906322B30250CDC0A1C4F0D7DB960D36FC32603DADB21BC6002222"
PROFILE = (
    "s3-quad-psram-copybench-4.21.0-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-phase-preserving-rotation-1084-control"
)
CAPABILITY = (
    "COPYBENCH_V4210_GDMA_RX_NULL_EXTMEM_PHASECYCLE_GAP_SOURCE1_ROTATE8_"
    "ORIGIN24_BOUNDARY_DUAL_RESET_EXTENDED_EPOCH_POST_CANARY_"
    "DESTINATION_ROTATE3_RUNTIME_PHASE_PRESERVING_ROTATION_1084_CONTROL"
)
BASELINE_PROFILE = "esp-sdr-iqtel2-quad-psram-0.1.0.bin"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
ALLOCATION_BYTES = 1_192_443


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def _radio_off(value: Any) -> bool:
    return isinstance(value, str) and "radio=off" in value and "wifi_started=0" in value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _trial(run: dict[str, Any], number: int) -> dict[str, Any] | None:
    rows = run.get("trials")
    if not isinstance(rows, list):
        return None
    return next((row for row in rows if int(row.get("trial", -1)) == number), None)


def summarize_cell(plan_cell: dict[str, Any], directory: Path) -> dict[str, Any]:
    run_path = directory / "copy-benchmark.json"
    uart_path = directory / "copy-benchmark.uart.jsonl"
    flash_path = directory / "flash-copybench-S3-B.json"
    restore_path = directory / "restore-S3-B-baseline.json"
    build_path = directory / "build-receipt.json"
    image_path = directory / "firmware.bin"
    run, flash, restore, build = (
        _read_json(path) for path in (run_path, flash_path, restore_path, build_path)
    )

    shift = int(plan_cell["shift"])
    pre_rotation = int(plan_cell["pre_rotation"])
    expected_name = f"v4.21.0-S3-B-shift{shift}-stride1084-pre{pre_rotation}-RX-TX"
    label = str(plan_cell["cell"])
    if directory.name != expected_name:
        raise ValueError(f"{label}: expected directory {expected_name}, got {directory.name}")
    if not uart_path.is_file() or not image_path.is_file():
        raise ValueError(f"{label}: UART capture or exact firmware artifact is missing")

    binary_sha = _sha256(image_path)
    if binary_sha != IMAGE_SHA256:
        raise ValueError(f"{label}: firmware.bin hash does not match the qualified v4.21 image")
    if build.get("profile") != PROFILE or build.get("sha256", "").upper() != IMAGE_SHA256:
        raise ValueError(f"{label}: build receipt does not identify the qualified image/profile")
    if build.get("target") != "esp32s3" or build.get("idf_commit") != IDF_COMMIT:
        raise ValueError(f"{label}: build target or pinned IDF identity differs")
    if build.get("radio_initialization") != "absent" or int(build.get("bytes", -1)) != image_path.stat().st_size:
        raise ValueError(f"{label}: build receipt has radio initialization or an image-size mismatch")

    if flash.get("board_id") != "S3-B" or flash.get("chip") != "ESP32-S3":
        raise ValueError(f"{label}: candidate flash receipt identifies a different target")
    if flash.get("result") != "PASS" or flash.get("app_write_verified") is not True:
        raise ValueError(f"{label}: app-only candidate installation did not verify")
    if flash.get("image_sha256", "").upper() != IMAGE_SHA256 or int(flash.get("image_bytes", -1)) != image_path.stat().st_size:
        raise ValueError(f"{label}: flash receipt image identity does not match firmware.bin")
    caps = flash.get("caps_reply")
    if not isinstance(caps, str) or CAPABILITY not in caps or "DSTMAP_V421" not in caps:
        raise ValueError(f"{label}: firmware did not report the v4.21 capability and map protocol")
    if not _radio_off(flash.get("safeinfo_reply")):
        raise ValueError(f"{label}: candidate startup SAFEINFO does not show radio off")

    if restore.get("result") != "PASS" or restore.get("board_id") != "S3-B":
        raise ValueError(f"{label}: baseline restoration did not pass on S3-B")
    if restore.get("image") != BASELINE_PROFILE or restore.get("image_sha256", "").upper() != BASELINE_SHA256:
        raise ValueError(f"{label}: restore receipt does not identify the recorded IQTEL2 baseline")
    if restore.get("post_flash_status_verified") is not True or not _radio_off(restore.get("safeinfo_reply")):
        raise ValueError(f"{label}: restored baseline status/radio state was not verified")

    if run.get("board_id") != "S3-B" or run.get("image_sha256", "").upper() != IMAGE_SHA256:
        raise ValueError(f"{label}: benchmark identity does not match S3-B and the candidate image")
    if run.get("runtime_phase_preserving_rotation_1084_control_instrumentation") is not True:
        raise ValueError(f"{label}: benchmark is missing v4.21 profile instrumentation")
    if not _radio_off(run.get("safeinfo_before")) or not _radio_off(run.get("safeinfo_after")):
        raise ValueError(f"{label}: benchmark SAFEINFO does not show radio off before and after")
    if run.get("errors") != []:
        raise ValueError(f"{label}: benchmark receipt contains reported errors")

    setup = run.get("setup")
    if not isinstance(setup, dict):
        raise ValueError(f"{label}: benchmark setup receipt is missing")
    checks = {
        "destination_stride_bytes": 1084,
        "destination_base_shift_bytes": shift,
        "pre_boundary_destination_rotation": pre_rotation,
        "post_reset_destination_rotation": 3,
        "reset_interval_operations": 5920,
    }
    for key, expected in checks.items():
        if int(setup.get(key, -1)) != expected:
            raise ValueError(f"{label}: setup {key} does not match {expected}")
    if setup.get("reset_sequence_order") != "RX-TX":
        raise ValueError(f"{label}: reset order differs from the preregistered RX-TX profile")
    if int(setup.get("destination_allocation_bytes", -1)) != ALLOCATION_BYTES:
        raise ValueError(f"{label}: fixed destination allocation changed")
    if int(run.get("runtime_destination_stride_bytes", -1)) != 1084:
        raise ValueError(f"{label}: runtime stride differs from 1,084 bytes")
    if int(run.get("runtime_destination_base_shift_bytes", -1)) != shift:
        raise ValueError(f"{label}: runtime shift differs from the selected plan cell")
    if int(run.get("runtime_pre_boundary_rotation", -1)) != pre_rotation:
        raise ValueError(f"{label}: runtime pre-boundary rotation differs from the selected plan cell")
    expected_ack = f"DSTMAP OK shift={shift} stride=1084 pre_rotation={pre_rotation}"
    if run.get("runtime_destination_map_ack") != expected_ack:
        raise ValueError(f"{label}: exact atomic DSTMAP acknowledgement mismatch")

    trial0 = _trial(run, 0)
    if trial0 is None or trial0.get("result") != "PASS" or int(trial0.get("operations", -1)) != 1099:
        raise ValueError(f"{label}: the 1,099-operation trial-0 baseline did not pass")
    if trial0.get("expected_crc32") != trial0.get("actual_crc32") or not trial0.get("guards_ok") or int(trial0.get("data_errors", -1)) != 0:
        raise ValueError(f"{label}: trial-0 baseline CRC/guard checks failed")

    mapped_base = int(str(setup["mapped_trial_1_destination_base_address"]), 16)
    window = []
    for item in plan_cell["primary_window"]:
        window.append({
            "operation": int(item["operation"]),
            "slot": int(item["slot"]),
            "destination_offset_bytes": int(item["destination_offset_from_mapped_base"]),
            "destination_address": f"0x{mapped_base + int(item['destination_offset_from_mapped_base']):08X}",
            "destination_phase_mod32": int(item["destination_phase_mod32"]),
        })

    timeout = run.get("dma_timeout_record")
    trial1 = _trial(run, 1)
    reset_records = run.get("boundary_reset_records", [])
    if not isinstance(reset_records, list):
        raise ValueError(f"{label}: boundary reset records are malformed")
    if timeout is not None:
        if reset_records:
            raise ValueError(f"{label}: timed-out run unexpectedly records a boundary reset")
        if run.get("result") != "INCONCLUSIVE" or run.get("copy_integrity_result") != "INCONCLUSIVE":
            raise ValueError(f"{label}: incomplete DMA run was incorrectly promoted from INCONCLUSIVE")
        if run.get("experiment_outcome") != "V421_DMA_COMPLETION_TIMEOUT":
            raise ValueError(f"{label}: timeout has an unexpected outcome classification")
        op = int(timeout.get("operation_index", -1))
        planned = next((row for row in window if row["operation"] == op), None)
        if planned is None:
            raise ValueError(f"{label}: timeout operation is outside the preregistered window")
        if timeout.get("stage") != "dma_completion_timeout":
            raise ValueError(f"{label}: unexpected timeout stage")
        if int(timeout.get("destination_slot", -1)) != planned["slot"]:
            raise ValueError(f"{label}: timeout slot differs from the planned destination")
        if int(timeout.get("dst_offset", -1)) != planned["destination_offset_bytes"]:
            raise ValueError(f"{label}: timeout offset differs from the planned destination")
        if timeout.get("dst_address", "").upper() != planned["destination_address"].upper():
            raise ValueError(f"{label}: timeout address differs from the planned destination")
        if int(timeout.get("dst_phase_mod32", -1)) != planned["destination_phase_mod32"]:
            raise ValueError(f"{label}: timeout phase differs from the planned destination")
        if op != 652:
            raise ValueError(f"{label}: observed timeout was not the preregistered op-652 event")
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
            raise ValueError(f"{label}: completed mapped trial is not an explicit PASS")
        if int(trial1.get("operations", -1)) != 5920 or trial1.get("result") != "PASS":
            raise ValueError(f"{label}: mapped epoch did not complete all 5,920 operations")
        if trial1.get("expected_crc32") != trial1.get("actual_crc32") or not trial1.get("guards_ok") or int(trial1.get("data_errors", -1)) != 0:
            raise ValueError(f"{label}: mapped epoch CRC/guard checks failed")
        canaries = run.get("boundary_internal_canaries", [])
        if len(canaries) != 1 or canaries[0].get("result") != "PASS":
            raise ValueError(f"{label}: boundary internal-memory canary did not pass")
        if len(reset_records) != 2 or [item.get("selected_reset_channel") for item in reset_records] != ["RX", "TX"]:
            raise ValueError(f"{label}: completed epoch did not record the RX-then-TX selective resets")
        if any(item.get("result") != "PASS" or int(item.get("reset_error", -1)) != 0 or item.get("radio_initialized") is not False for item in reset_records):
            raise ValueError(f"{label}: an executed selective-reset receipt failed or reported radio initialization")
        if run.get("experiment_outcome") != "BOUNDARY_DUAL_RESET_EPOCH_COMPLETED":
            raise ValueError(f"{label}: completed epoch has an unexpected outcome classification")
        disposition = "PASS"
        mapped_result = {
            "completion": "full mapped epoch",
            "operations": int(trial1["operations"]),
            "expected_crc32": trial1["expected_crc32"],
            "actual_crc32": trial1["actual_crc32"],
            "guards_ok": bool(trial1["guards_ok"]),
            "data_errors": int(trial1["data_errors"]),
            "internal_canary": "PASS",
            "boundary_resets_executed": [item["selected_reset_channel"] for item in reset_records],
            "reset_boundaries": [int(value) for value in setup.get("global_boundary_attempts", [])],
        }

    return {
        "cell": label,
        "tuple": {"shift_bytes": shift, "stride_bytes": 1084, "pre_boundary_rotation": pre_rotation},
        "planned_operation_652": next(row for row in window if row["operation"] == 652),
        "pre_boundary_phase_history_sha256": plan_cell["pre_boundary_phase_history_sha256"],
        "phase28_starts_before_boundary": int(plan_cell["phase28_starts_before_boundary"]),
        "mapped_destination_base_address": setup["mapped_trial_1_destination_base_address"],
        "disposition": disposition,
        "experiment_outcome": run.get("experiment_outcome"),
        "trial0": {"result": trial0["result"], "operations": int(trial0["operations"]), "crc32": trial0["actual_crc32"]},
        "mapped_trial": mapped_result,
        "candidate_flash": "PASS",
        "radio_off_before_and_after": True,
        "baseline_restoration": "PASS",
        "firmware_sha256": IMAGE_SHA256,
        "firmware_bytes": image_path.stat().st_size,
        "uart_sha256": _sha256(uart_path),
        "evidence": {
            "directory": _relative(directory),
            "benchmark_receipt": _relative(run_path),
            "uart_log": _relative(uart_path),
            "firmware": _relative(image_path),
            "build_receipt": _relative(build_path),
            "flash_receipt": _relative(flash_path),
            "restore_receipt": _relative(restore_path),
        },
    }


def collect() -> dict[str, Any]:
    plan = _read_json(PLAN_PATH)
    if plan.get("schema") != "sdr8266.s3-v421-phase-preserving-rotation-plan.v1" or plan.get("errors"):
        raise ValueError("the offline v4.21 plan is invalid or has an unexpected schema")
    cells = []
    for raw in plan.get("cells", []):
        plan_cell = derive_cell(raw)
        directory = RESULTS_ROOT / (
            f"v4.21.0-S3-B-shift{raw['shift']}-stride1084-pre{raw['pre_rotation']}-RX-TX"
        )
        cells.append(summarize_cell(plan_cell, directory))
    counts = {key: sum(cell["disposition"] == key for cell in cells) for key in ("PASS", "INCONCLUSIVE", "FAIL")}
    if len(cells) != 4 or sum(counts.values()) != 4:
        raise ValueError("the complete four-cell v4.21 matrix is not present")
    by_tuple = {(cell["tuple"]["shift_bytes"], cell["tuple"]["pre_boundary_rotation"]): cell for cell in cells}
    for shift in (84, 87):
        zero, eight = by_tuple[(shift, 0)], by_tuple[(shift, 8)]
        if zero["pre_boundary_phase_history_sha256"] != eight["pre_boundary_phase_history_sha256"]:
            raise ValueError(f"shift +{shift}: rotation pair does not preserve phase history")
        if zero["disposition"] != eight["disposition"]:
            raise ValueError(f"shift +{shift}: rotation pair dispositions differ")
        if int(eight["planned_operation_652"]["destination_address"], 16) - int(zero["planned_operation_652"]["destination_address"], 16) != 8672:
            raise ValueError(f"shift +{shift}: operation-652 physical address delta is not 8,672 bytes")

    return {
        "schema": "sdr8266.s3-v421-phase-preserving-rotation-physical-summary.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "evidence_scope": "physical S3-B, radio-disabled GDMA/internal-source to quad-PSRAM copy experiment; no RF acquisition or transmission",
        "board": {"id": "S3-B", "chip": "ESP32-S3", "port": "COM27", "flash_bytes": 4_194_304, "psram_bytes_reported": 2_097_152},
        "firmware": {
            "profile": PROFILE,
            "sha256": IMAGE_SHA256,
            "bytes": 251_968,
            "idf_commit": IDF_COMMIT,
            "startup_radio_initialization": "absent",
            "fixed_destination_allocation_bytes": ALLOCATION_BYTES,
            "baseline_image": BASELINE_PROFILE,
            "baseline_sha256": BASELINE_SHA256,
        },
        "summary": counts,
        "cells": cells,
        "interpretation": [
            "Both +84 cells timed out at operation 652, phase 28; both +87 cells completed all 5,920 mapped operations with matching CRCs, guards, and internal canary.",
            "At each fixed base shift, changing pre-boundary slot rotation from 0 to 8 moved operation 652 by 8,672 bytes while preserving the full pre-boundary modulo-32 phase history; it did not change that pair's observed outcome.",
            "The outcome remains associated with the +84/+87 base-shift phase classes across v4.20 and v4.21. This does not establish phase as the cause or exclude other address, controller, or timing interactions.",
            "All four used the same radio-off candidate, allocation, and configured RX-TX schedule. Both +87 runs reached and passed the two resets and internal canary; both +84 runs timed out at operation 652 before the first scheduled reset, so no reset was executed in those arms.",
            "A timeout is retained as INCONCLUSIVE for mapped-copy integrity; it is not treated as data corruption or a pass.",
        ],
        "limitations": [
            "One physical execution per tuple on S3-B; no repeatability estimate across boards or environmental conditions.",
            "The instrumented copybench profile may perturb timing; results apply to the tested schedule and firmware.",
            "No calibrated RF measurement, receiver acquisition, custom transmission, or radio-link evidence is part of this memory-copy experiment.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# v4.21 phase-preserving rotation physical matrix",
        "",
        f"Generated {report['created_utc']} by validating each raw benchmark, UART, build, flash, and restore receipt.",
        "",
        f"- Board: {report['board']['id']} ({report['board']['chip']}, {report['board']['port']}); reported flash {report['board']['flash_bytes']:,} B and PSRAM {report['board']['psram_bytes_reported']:,} B.",
        f"- Firmware: `{report['firmware']['profile']}`, SHA-256 `{report['firmware']['sha256']}`, {report['firmware']['bytes']:,} B; IDF `{report['firmware']['idf_commit']}`.",
        f"- Fixed destination allocation: {report['firmware']['fixed_destination_allocation_bytes']:,} B; startup radio initialization absent.",
        f"- Dispositions: {report['summary']['PASS']} PASS, {report['summary']['INCONCLUSIVE']} INCONCLUSIVE, {report['summary']['FAIL']} FAIL.",
        "",
        "| Cell | Shift / pre-rotation | Op 652 slot / phase | Observed destination | Disposition | Mapped result / resets |",
        "|---|---:|---:|---|---|---|",
    ]
    for cell in report["cells"]:
        selected = cell["tuple"]
        op = cell["planned_operation_652"]
        result = cell["mapped_trial"]
        if cell["disposition"] == "INCONCLUSIVE":
            mapped = f"timeout op {result['operation']}, phase {result['destination_phase_mod32']}; no reset"
        else:
            mapped = f"PASS, {result['operations']:,} ops, CRC `{result['actual_crc32']}`; RX→TX resets"
        lines.append(
            f"| {cell['cell']} | +{selected['shift_bytes']} / {selected['pre_boundary_rotation']} | "
            f"{op['slot']} / {op['destination_phase_mod32']} | `{op['destination_address']}` | "
            f"**{cell['disposition']}** | {mapped} |"
        )
    lines.extend(["", "## Interpretation", ""])
    lines.extend(f"- {item}" for item in report["interpretation"])
    lines.extend(["", "## Raw evidence", ""])
    for cell in report["cells"]:
        lines.extend([f"### {cell['cell']}", "", f"- Disposition: **{cell['disposition']}**; trial 0 passed {cell['trial0']['operations']:,} operations; candidate flash and baseline restoration both PASS."])
        evidence_dir = Path(cell["evidence"]["directory"]).name
        for key, label in (
            ("benchmark_receipt", "Benchmark"),
            ("uart_log", "UART capture"),
            ("firmware", "Exact firmware"),
            ("build_receipt", "Build"),
            ("flash_receipt", "Flash"),
            ("restore_receipt", "Restore"),
        ):
            filename = Path(cell["evidence"][key]).name
            lines.append(f"- {label}: [{filename}]({evidence_dir}/{filename})")
        lines.append(f"- UART SHA-256: `{cell['uart_sha256']}`; firmware SHA-256: `{cell['firmware_sha256']}`.")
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
    json_path = args.output_dir / "v421-phase-preserving-rotation-summary.json"
    markdown_path = args.output_dir / "v421-phase-preserving-rotation-summary.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"json": _relative(json_path), "markdown": _relative(markdown_path), "summary": report["summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
