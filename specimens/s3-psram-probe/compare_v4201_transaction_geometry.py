#!/usr/bin/env python3
"""Validate the same-image v4.20.1 phase-28 geometry pass/timeout pair."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_ROOT = ROOT / "evidence/physical/auxiliary"
PROFILE = (
    "s3-quad-psram-copybench-4.20.1-rx-null-extmem-phasecycle-gap32-"
    "source1-rotate8-origin24-boundary-dual-reset-extended-epoch-"
    "post-canary-destination-rotate3-runtime-stride-rotation-1084-1085-"
    "transaction-geometry-v3.7-control"
)
PASS_DIR = EVIDENCE_ROOT / (
    "s3-psram-copybench-v4201-transaction-geometry-v37-attempt04/"
    "v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX"
)
TIMEOUT_DIR = EVIDENCE_ROOT / (
    "s3-psram-copybench-v4201-transaction-geometry-v37-attempt05/"
    "v4.20.1-S3-B-shift84-stride1084-pre0-RX-TX"
)
PRIOR_TIMEOUT = EVIDENCE_ROOT / (
    "s3-psram-copybench-v422-transaction-geometry-v3.7/attempt03/"
    "v4.21.0-S3-B-shift84-stride1084-pre0-RX-TX/copy-benchmark.json"
)
V420_PLAN = ROOT / "evidence/offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.json"
DISPOSITION_PATHS = (
    EVIDENCE_ROOT / "s3-psram-copybench-v423-transaction-geometry-v3.7/attempt01/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX/attempt-disposition.json",
    EVIDENCE_ROOT / "s3-psram-copybench-v423-transaction-geometry-v3.7/attempt02/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX/attempt-disposition.json",
    EVIDENCE_ROOT / "s3-psram-copybench-v423-transaction-geometry-v3.7/attempt03/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX/attempt-disposition.json",
)
OUTPUT_DIR = ROOT / "evidence/offline"


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON evidence {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return data


def rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def geometry_from_pass(run: dict[str, Any]) -> dict[str, Any]:
    snapshots = run.get("boundary_snapshots")
    require(isinstance(snapshots, list), "passing cell has no boundary snapshots")
    candidates = []
    for item in snapshots:
        snapshot = item.get("gdma_snapshot", {}) if isinstance(item, dict) else {}
        geometry = snapshot.get("transaction_geometry") if isinstance(snapshot, dict) else None
        if isinstance(geometry, dict) and geometry.get("valid") is True:
            if geometry.get("current_start_attempt") == 1752:
                candidates.append(geometry)
    require(len(candidates) >= 1, "passing cell has no valid attempt-1,752 transaction geometry")
    require(all(item == candidates[0] for item in candidates), "pass boundary snapshots disagree on geometry")
    return candidates[0]


def projected_cell_window(run: dict[str, Any], tuple_values: dict[str, int],
                          measured_op652_address: int) -> list[dict[str, Any]]:
    """Project adjacent destination transactions from the acknowledged app mapping."""
    setup = run.get("setup", {})
    base_text = setup.get("mapped_trial_1_destination_base_address")
    require(isinstance(base_text, str), "run lacks its acknowledged mapped-trial base address")
    base_address = int(base_text, 0)
    stride = tuple_values["stride_bytes"]
    pre_rotation = tuple_values["pre_boundary_rotation"]
    projected = []
    for operation in (651, 652):
        rotation = 3 if operation >= 655 else pre_rotation
        slot = (operation + rotation) % 1098
        address = base_address + slot * stride
        head = (-address) % 32
        tail = (address + 1052) % 32
        small = head >= 1052 or tail >= 1052
        if small:
            head, body, tail = 1052, 0, 0
        else:
            body = 1052 - head - tail
        projected.append({
            "operation_index": operation,
            "destination_slot": slot,
            "destination_addr": f"0x{address:08X}",
            "destination_phase_mod32": address % 32,
            "transfer_bytes": 1052,
            "modeled_rx_head_body_tail_bytes": [head, body, tail],
            "status": "source-derived projection; operation 652 address is physically measured",
        })
    require(int(projected[1]["destination_addr"], 0) == measured_op652_address,
            "source-derived operation-652 address differs from physical transaction geometry")
    return projected


def validate_install_restore(run_dir: Path, run: dict[str, Any], build: dict[str, Any]) -> dict[str, Any]:
    flash = read_json(run_dir / "flash-copybench-S3-B.json")
    restore = read_json(run_dir / "restore-S3-B-baseline.json")
    require(flash.get("result") == "PASS", f"candidate install did not pass: {run_dir}")
    require(flash.get("app_write_verified") is True and flash.get("post_flash_status_verified") is True,
            f"candidate app or runtime identity was not verified: {run_dir}")
    require(flash.get("image_sha256", "").upper() == build.get("sha256", "").upper(),
            f"candidate flash hash differs from build receipt: {run_dir}")
    info_reply = flash.get("info_reply", "")
    require(PROFILE in info_reply and '"radio_initialized":false' in info_reply,
            f"candidate INFO identity or radio state is wrong: {run_dir}")
    require("radio=off" in flash.get("safeinfo_reply", ""),
            f"candidate did not verify SAFEINFO radio=off: {run_dir}")
    require(restore.get("result") == "PASS" and restore.get("post_flash_status_verified") is True,
            f"qualified baseline restore failed: {run_dir}")
    require(restore.get("image_sha256", "").upper() ==
            "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA",
            f"restored application is not the enrolled IQTEL2 baseline: {run_dir}")
    require("radio=off" in restore.get("safeinfo_reply", ""),
            f"restored baseline did not verify radio=off: {run_dir}")
    require("radio=off" in run.get("safeinfo_before", "") and
            "radio=off" in run.get("safeinfo_after", ""),
            f"benchmark SAFEINFO does not show radio off: {run_dir}")
    return {
        "candidate_flash_receipt": rel(run_dir / "flash-copybench-S3-B.json"),
        "candidate_flash_result": flash["result"],
        "restore_receipt": rel(run_dir / "restore-S3-B-baseline.json"),
        "restore_result": restore["result"],
        "radio_state": "off_before_during_and_after",
    }


def collect() -> dict[str, Any]:
    runs: dict[str, dict[str, Any]] = {}
    builds: dict[str, dict[str, Any]] = {}
    for label, run_dir in (("pass_control", PASS_DIR), ("timeout_anchor", TIMEOUT_DIR)):
        run = read_json(run_dir / "copy-benchmark.json")
        build = read_json(run_dir / "build-receipt.json")
        require(run.get("board_id") == "S3-B", f"unexpected board in {label}")
        require(run.get("firmware_info", {}).get("profile") == PROFILE,
                f"unexpected running profile in {label}")
        require(build.get("profile") == PROFILE and build.get("radio_initialization") == "absent",
                f"unexpected build profile or radio initialization in {label}")
        require(run.get("image_sha256", "").upper() == build.get("sha256", "").upper(),
                f"benchmark image hash differs from build receipt in {label}")
        require(run.get("build_receipt_sha256", "").upper() == sha256(run_dir / "build-receipt.json"),
                f"benchmark does not bind its build receipt in {label}")
        artifact = ROOT / "specimens/s3-psram-probe/artifacts" / build["artifact"]
        require(artifact.exists() and sha256(artifact) == build["sha256"].upper(),
                f"canonical candidate artifact hash mismatch in {label}")
        safety = validate_install_restore(run_dir, run, build)
        runs[label] = run
        builds[label] = {
            "profile": build["profile"],
            "artifact": build["artifact"],
            "bytes": build["bytes"],
            "sha256": build["sha256"],
            "receipt_sha256": sha256(run_dir / "build-receipt.json"),
            "idf_commit": build["idf_commit"],
            "gdma_patch_sha256": build["gdma_instrumentation_patch_sha256"],
            "radio_initialization": build["radio_initialization"],
        }
        builds[label]["safety"] = safety

    passed = runs["pass_control"]
    timeout = runs["timeout_anchor"]
    same_image = builds["pass_control"]["sha256"].upper() == builds["timeout_anchor"]["sha256"].upper()
    require(same_image, "phase-28 PASS and timeout cells did not use the same firmware image")
    require(passed.get("result") == "PASS" and passed.get("copy_integrity_result") == "PASS" and
            passed.get("device_completion_result") == "PASS", "phase-28 control did not fully pass")
    pass_trials = passed.get("trials", [])
    require(len(pass_trials) == 2 and pass_trials[1].get("operations") == 5920 and
            pass_trials[1].get("expected_crc32") == "1A4E76D8" and
            pass_trials[1].get("actual_crc32") == "1A4E76D8", "pass control lacks full-epoch CRC evidence")
    require(timeout.get("result") == "INCONCLUSIVE" and
            timeout.get("experiment_outcome") == "V420_DMA_COMPLETION_TIMEOUT" and
            timeout.get("copy_integrity_result") == "INCONCLUSIVE" and
            timeout.get("summary", {}).get("timeout_geometry_verified") is True,
            "+84/1084 anchor is not the validated operation-652 timeout")
    failure_record = timeout.get("dma_timeout_record")
    require(isinstance(failure_record, dict) and failure_record.get("operation_index") == 652 and
            failure_record.get("stage") == "dma_completion_timeout" and
            failure_record.get("radio_initialized") is False,
            "timeout record lacks the expected radio-off operation-652 evidence")
    require(not timeout.get("boundary_reset_records"), "timeout unexpectedly reached a boundary reset")

    passing_geometry = geometry_from_pass(passed)
    timeout_snapshot = failure_record["gdma_snapshot"]
    timeout_geometry = timeout_snapshot.get("transaction_geometry")
    require(isinstance(timeout_geometry, dict) and timeout_geometry.get("valid") is True,
            "timeout record lacks valid transaction geometry")
    require(passing_geometry.get("current_start_attempt") == timeout_geometry.get("current_start_attempt") == 1752,
            "geometry records are not aligned at global attempt 1,752")
    geometry_shape_fields = (
        "source_addr", "stash_addr", "transfer_length", "cache_line_size",
        "tx_data_node_count", "rx_data_node_count", "rx_link_item_count",
        "rx_head_length", "rx_body_length", "rx_tail_length",
        "rx_mount_result", "tx_mount_result",
    )
    same_shape = {key: passing_geometry.get(key) for key in geometry_shape_fields}
    require(all(passing_geometry.get(key) == timeout_geometry.get(key) for key in geometry_shape_fields),
            "phase-28 PASS and timeout transaction geometry shapes differ")
    pass_address = int(passing_geometry["destination_addr"], 0)
    timeout_address = int(timeout_geometry["destination_addr"], 0)
    require(pass_address % 32 == timeout_address % 32 == 28,
            "the compared physical destination addresses are not both phase 28")

    prior = read_json(PRIOR_TIMEOUT)
    prior_record = prior.get("dma_timeout_record", {})
    prior_gdma = prior_record.get("gdma_snapshot", {})
    current_gdma_without_geometry = {k: v for k, v in timeout_snapshot.items() if k != "transaction_geometry"}
    prior_gdma_without_geometry = {k: v for k, v in prior_gdma.items() if k != "transaction_geometry"}
    require(current_gdma_without_geometry == prior_gdma_without_geometry,
            "v4.20.1 timeout endpoint differs from the retained v4.21 timeout snapshot")
    require(timeout_geometry == prior_gdma.get("transaction_geometry"),
            "v4.20.1 and v4.21 +84 timeout geometry records differ")

    plan = read_json(V420_PLAN)
    cells = {cell["cell"]: cell for cell in plan.get("cells", [])}
    require(cells.get("anchor-1084-shift84", {}).get("phase28_starts_before_operation_652") == 81 and
            cells.get("phase28-align0", {}).get("phase28_starts_before_operation_652") == 20,
            "offline v4.20 phase-history plan no longer matches the selected cells")

    dispositions = [read_json(path) for path in DISPOSITION_PATHS]
    require([item.get("accepted_as_measurement") for item in dispositions] == [False, False, False],
            "a rejected/pretrial attempt is incorrectly accepted as a measurement")
    require(all(item.get("baseline_restore_result") == "PASS" and
                item.get("radio_after_restore") == "off" for item in dispositions),
            "a rejected/pretrial attempt lacks verified restoration")

    pass_addr_text = passing_geometry["destination_addr"]
    timeout_addr_text = timeout_geometry["destination_addr"]
    timeout_tuple = {"shift_bytes": 84, "stride_bytes": 1084, "pre_boundary_rotation": 0}
    pass_tuple = {"shift_bytes": 84, "stride_bytes": 1085, "pre_boundary_rotation": 4}
    timeout_window = projected_cell_window(runs["timeout_anchor"], timeout_tuple,
                                           timeout_address)
    pass_window = projected_cell_window(runs["pass_control"], pass_tuple, pass_address)
    return {
        "schema": "sdr8266.s3-v4201-transaction-geometry-comparison.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "scope": "offline validation of two radio-off S3-B physical receipts; no hardware access",
        "same_image_used_for_both_cells": same_image,
        "builds": builds,
        "cells": {
            "timeout_anchor": {
                "tuple": timeout_tuple,
                "result": "INCONCLUSIVE",
                "experiment_outcome": timeout.get("experiment_outcome"),
                "operation_index": failure_record["operation_index"],
                "global_start_attempt": timeout_geometry["current_start_attempt"],
                "destination_addr": timeout_addr_text,
                "destination_phase_mod32": timeout_address % 32,
                "operations_651_652": timeout_window,
                "geometry": timeout_geometry,
                "gdma_endpoint": {
                    "fsm_state": timeout_snapshot.get("fsm_state"),
                    "rx_starts": timeout_snapshot.get("rx_start_attempt_count"),
                    "tx_starts": timeout_snapshot.get("tx_start_attempt_count"),
                    "rx_completed_eof": timeout_snapshot.get("rx_normal_eof_count"),
                    "tx_completed_eof": timeout_snapshot.get("tx_eof_count"),
                    "application_callbacks": failure_record.get("application_callbacks"),
                    "rx_link_parked": timeout_snapshot.get("rx_link_parked"),
                    "tx_link_parked": timeout_snapshot.get("tx_link_parked"),
                    "rx_descriptor_errors": timeout_snapshot.get("rx_descriptor_error_count"),
                    "tx_descriptor_errors": timeout_snapshot.get("tx_descriptor_error_count"),
                    "extmem_reject_raw": timeout_snapshot.get("extmem_reject_raw"),
                },
                "evidence": rel(TIMEOUT_DIR / "copy-benchmark.json"),
            },
            "phase28_pass_control": {
                "tuple": pass_tuple,
                "result": "PASS",
                "mapped_operations": pass_trials[1]["operations"],
                "crc32": pass_trials[1]["actual_crc32"],
                "global_start_attempt": passing_geometry["current_start_attempt"],
                "destination_addr": pass_addr_text,
                "destination_phase_mod32": pass_address % 32,
                "operations_651_652": pass_window,
                "geometry": passing_geometry,
                "evidence": rel(PASS_DIR / "copy-benchmark.json"),
            },
        },
        "comparison": {
            "same_transaction_shape_fields": same_shape,
            "same_rx_head_body_tail_lengths": [4, 1024, 24],
            "same_source_and_stash": True,
            "same_node_counts_link_items_and_mount_results": True,
            "same_phase_at_target_operation": True,
            "absolute_destination_address_delta_bytes": abs(pass_address - timeout_address),
            "prior_v421_timeout_non_geometry_snapshot_identical": True,
            "prior_v421_timeout_geometry_exactly_matches": True,
            "phase28_starts_before_operation_652": {
                "timeout_stride1084_pre0": cells["anchor-1084-shift84"]["phase28_starts_before_operation_652"],
                "pass_stride1085_pre4": cells["phase28-align0"]["phase28_starts_before_operation_652"],
            },
        },
        "rejected_attempts": [
            {"attempt": item.get("attempt"), "benchmark_disposition": item.get("benchmark_disposition"),
             "copy_integrity_disposition": item.get("copy_integrity_disposition"),
             "accepted_as_measurement": item.get("accepted_as_measurement"),
             "firmware_identity_match": item.get("firmware_identity_match"),
             "baseline_restore_result": item.get("baseline_restore_result"),
             "radio_after_restore": item.get("radio_after_restore"),
             "evidence": rel(path)}
            for item, path in zip(dispositions, DISPOSITION_PATHS, strict=True)
        ],
        "interpretation": [
            "The 4/1,024/24-byte RX split, node counts, link count, and mount results are identical in one completed and one timed-out phase-28 transaction under the same binary. Split shape alone is insufficient to explain the timeout.",
            "The completed control changes stride, pre-boundary rotation, destination address, and prior phase history; this pair does not isolate which change alters completion.",
            "The v4.20.1 timeout's non-geometry GDMA endpoint snapshot matches the retained v4.21 +84 timeout field for field, and its captured transaction_geometry object matches exactly. This supports repeatability of the endpoint, not causation.",
            "Mapped-copy integrity for operation 652 remains INCONCLUSIVE because the operation did not complete; no descriptor-memory inspection or additional MMIO read was performed by the geometry instrumentation.",
        ],
        "next_research_step": "Implement a fail-closed, radio-off operation-651 one-byte destination-bias control and host validator. Run bias-zero and crossover arms on S3-B for both tuples, requiring the physically measured operation-652 address and 4/1,024/24 split to remain fixed within each pair; classify any operation-652 timeout as INCONCLUSIVE.",
    }


def render(report: dict[str, Any]) -> str:
    fail = report["cells"]["timeout_anchor"]
    passed = report["cells"]["phase28_pass_control"]
    lines = [
        "# v4.20.1 measured transaction-geometry comparison",
        "",
        f"Generated {report['created_utc']} from preserved S3-B receipts. No new hardware access was performed by this comparison.",
        "",
        f"Both cells used the same radio-off image, SHA-256 `{report['builds']['pass_control']['sha256']}`, and the same v3.7 geometry instrumentation.",
        "",
        "| Cell | Shift / stride / pre-rotation | Result | Op 652 destination | Phase | RX head/body/tail | Full mapped epoch |",
        "|---|---:|---|---|---:|---:|---:|",
        f"| Timeout anchor | +84 / 1084 / 0 | **INCONCLUSIVE** at op {fail['operation_index']} | `{fail['destination_addr']}` | {fail['destination_phase_mod32']} | 4 / 1024 / 24 B | not completed |",
        f"| Passing control | +84 / 1085 / 4 | **PASS** | `{passed['destination_addr']}` | {passed['destination_phase_mod32']} | 4 / 1024 / 24 B | {passed['mapped_operations']} ops, CRC `{passed['crc32']}` |",
        "",
        "Both snapshots were captured at global start attempt 1,752. They share the 1,052-byte transfer, 32-byte cache line, source and stash, one TX data node, one RX data node, four RX link items, and zero mount errors. Their destination addresses differ by 4,992 bytes but have the same modulo-32 phase.",
        "The acknowledged v4.20 mapping predicts the preceding operation 651 was phase 0 with a 0/1,024/28 split in the timeout cell, and phase 31 with a 1/1,024/27 split in the passing cell. Those operation-651 addresses/splits are source-derived, not separately captured hardware measurements; operation 652 geometry is physically measured.",
        "",
        "## Timeout endpoint",
        "",
        f"The timeout record shows {fail['gdma_endpoint']['rx_starts']} RX/TX start attempts versus {fail['gdma_endpoint']['rx_completed_eof']} RX and {fail['gdma_endpoint']['tx_completed_eof']} TX EOFs and {fail['gdma_endpoint']['application_callbacks']} application callbacks. The sampled FSM state is `{fail['gdma_endpoint']['fsm_state']}`; RX is unparked, TX is parked, descriptor errors are zero, and EXTMEM_REJECT is `{fail['gdma_endpoint']['extmem_reject_raw']}`. These are post-timeout endpoint observations.",
        "",
        "The non-geometry GDMA snapshot is field-for-field identical to the retained v4.21 +84 timeout. The `transaction_geometry` record also matches that earlier +84 timeout exactly.",
        "",
        "## Interpretation limits",
        "",
        "- The measured 4/1,024/24 split occurs in both a completed and a timed-out transaction, so split lengths alone are not sufficient to explain the timeout.",
        "- The pass and timeout still differ in stride, pre-boundary rotation, absolute destination, and prior phase history. This pair does not isolate the cause.",
        "- The incomplete mapped payload remains **INCONCLUSIVE** for copy integrity.",
        "- The v3.7 geometry instrumentation adds software-owned setup metadata only; no descriptor memory was inspected and no RF was initialized or used.",
        "",
        "## Retained pre-benchmark attempts",
        "",
        "Attempts 01–03 are preserved with explicit [disposition receipts](../physical/auxiliary/s3-psram-copybench-v423-transaction-geometry-v3.7/attempt01/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX/attempt-disposition.json), [02](../physical/auxiliary/s3-psram-copybench-v423-transaction-geometry-v3.7/attempt02/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX/attempt-disposition.json), and [03](../physical/auxiliary/s3-psram-copybench-v423-transaction-geometry-v3.7/attempt03/v4.20.1-S3-B-shift84-stride1085-pre4-RX-TX/attempt-disposition.json). Each restored the qualified baseline and verified radio off; none is accepted as measurement.",
        "",
        "## Source receipts",
        "",
        f"- [Passing cell benchmark]({os.path.relpath(ROOT / report['cells']['phase28_pass_control']['evidence'], OUTPUT_DIR).replace(os.sep, '/')})",
        f"- [Timeout cell benchmark]({os.path.relpath(ROOT / report['cells']['timeout_anchor']['evidence'], OUTPUT_DIR).replace(os.sep, '/')})",
        f"- [v4.20 stride/rotation schedule](../offline/s3-psram-copybench-20261203-v420-stride-rotation-plan.md)",
        "",
        "## Next step",
        "",
        report["next_research_step"],
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    report = collect()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / "s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.json"
    markdown_path = OUTPUT_DIR / "s3-psram-copybench-20261203-v4201-transaction-geometry-comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render(report), encoding="utf-8")
    print(json.dumps({"json": rel(json_path), "markdown": rel(markdown_path),
                      "same_shape": report["comparison"]["same_rx_head_body_tail_lengths"],
                      "timeout_snapshot_matches_v421": report["comparison"]["prior_v421_timeout_non_geometry_snapshot_identical"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
