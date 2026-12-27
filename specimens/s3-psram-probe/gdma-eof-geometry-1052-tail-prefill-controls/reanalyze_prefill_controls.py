#!/usr/bin/env python3
"""Reanalyze retained DMA/control captures without touching the boards."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

import capture_prefill_controls as CAPTURE


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def reanalyze(source: Path, destination: Path, expected_board: str) -> dict[str, Any]:
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite derived analysis: {destination}")
    original = json.loads(source.read_text(encoding="utf-8"))
    if (original.get("schema") != "s3-gdma-eof-geometry-1052-tail-prefill-controls-capture/1"
            or original.get("board_id") != expected_board
            or original.get("radio_initialized") is not False
            or original.get("firmware_image_sha256") != CAPTURE.sha256(
                CAPTURE.ARTIFACTS / f"{CAPTURE.PROFILE}.bin")):
        raise ValueError(f"source receipt identity, scope, or image mismatch: {source}")

    analyzed_runs: list[dict[str, Any]] = []
    for run in original.get("runs", []):
        records = run.get("raw_probe_records")
        if not isinstance(records, list):
            records = []
        operation = run.get("operation")
        extension = run.get("extension_bytes")
        fill = run.get("prefill_byte")
        command_id = run.get("command_id")
        if (operation not in {"DMA", "NO_DMA", "CPU_ZERO"}
                or not isinstance(extension, int)
                or not isinstance(fill, int)
                or not isinstance(command_id, int)):
            analyzed = {
                "result": "INCONCLUSIVE",
                "validation_issues": ["source row is missing operation/case correlation fields"],
                "raw_probe_records": records,
            }
        elif operation == "DMA":
            analyzed = CAPTURE.BASE.analyze_run(extension, fill, command_id, records)
            analyzed["operation"] = "DMA"
            analyzed["full_allocation_sha256"] = CAPTURE.full_allocation_sha256(records)
        else:
            analyzed = CAPTURE.analyze_control(operation, fill, command_id, records)
        analyzed_runs.append({
            "sequence": run.get("sequence"),
            "repeat": run.get("repeat"),
            "operation": operation,
            "extension_bytes": extension,
            "tx_descriptor_length_bytes": run.get("tx_descriptor_length_bytes"),
            "prefill_byte": fill,
            **analyzed,
        })

    matrix_complete = (
        len(analyzed_runs) == original.get("repetitions_per_condition", 0) * len(CAPTURE.CONDITIONS)
        and all(row.get("result") in {"PASS", "FAIL"} for row in analyzed_runs)
    )
    result = {
        "schema": "s3-gdma-eof-geometry-1052-tail-prefill-controls-reanalysis/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "board_id": expected_board,
        "port": original.get("port"),
        "radio_initialized": original.get("radio_initialized"),
        "firmware_image_sha256": original.get("firmware_image_sha256"),
        "build_receipt_sha256": original.get("build_receipt_sha256"),
        "source_capture": source.name,
        "source_capture_sha256": sha256(source),
        "source_capture_result": original.get("result"),
        "source_analyzer_version": original.get("analyzer_version"),
        "reanalysis_script_sha256": sha256(Path(__file__).resolve()),
        "analyzer_sha256": CAPTURE.sha256(Path(CAPTURE.__file__).resolve()),
        "repetitions_per_condition": original.get("repetitions_per_condition"),
        "condition_matrix": original.get("condition_matrix"),
        "runs": analyzed_runs,
        "result": "COMPLETE_ANALYZED_MATRIX" if matrix_complete else "INCONCLUSIVE",
        "scope": "Offline deterministic reanalysis of retained radio-off captures. No device access or physical operation occurred.",
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def compare(board_a: dict[str, Any], board_b: dict[str, Any], destination: Path) -> dict[str, Any]:
    errors: list[str] = []
    keyed: list[dict[tuple[str, int, int, int], dict[str, Any]]] = []
    for receipt in (board_a, board_b):
        rows = receipt.get("runs", [])
        mapping: dict[tuple[str, int, int, int], dict[str, Any]] = {}
        for row in rows:
            key = (row.get("operation"), row.get("extension_bytes"),
                   row.get("prefill_byte"), row.get("repeat"))
            if None in key or key in mapping:
                errors.append(f"{receipt.get('board_id')}: duplicate or incomplete condition key {key}")
                continue
            mapping[key] = row
        expected = {
            (operation, extension, fill, repeat)
            for operation, extension, fill in CAPTURE.CONDITIONS
            for repeat in range(1, 4)
        }
        if set(mapping) != expected:
            errors.append(f"{receipt.get('board_id')}: condition/repetition matrix is incomplete")
        if receipt.get("result") != "COMPLETE_ANALYZED_MATRIX":
            errors.append(f"{receipt.get('board_id')}: reanalysis is not complete")
        keyed.append(mapping)

    pairs: list[dict[str, Any]] = []
    for key in sorted(set(keyed[0]) & set(keyed[1])):
        left, right = keyed[0][key], keyed[1][key]
        hashes_match = left.get("full_allocation_sha256") == right.get("full_allocation_sha256")
        statuses_match = (left.get("result"), left.get("target_result")) == (
            right.get("result"), right.get("target_result"))
        if not hashes_match:
            errors.append(f"{key}: full-allocation hash differs across boards")
        if not statuses_match:
            errors.append(f"{key}: analyzed outcomes differ across boards")
        pairs.append({
            "condition": list(key),
            "full_allocation_hashes_match": hashes_match,
            "analyzed_outcomes_match": statuses_match,
            "full_allocation_sha256": left.get("full_allocation_sha256"),
            "result": left.get("result"),
            "target_result": left.get("target_result"),
        })

    out = {
        "schema": "s3-gdma-eof-geometry-1052-tail-prefill-controls-cross-board-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "board_a": board_a.get("board_id"),
        "board_b": board_b.get("board_id"),
        "board_a_reanalysis_sha256": hashlib.sha256(json.dumps(board_a, sort_keys=True).encode()).hexdigest().upper(),
        "board_b_reanalysis_sha256": hashlib.sha256(json.dumps(board_b, sort_keys=True).encode()).hexdigest().upper(),
        "paired_conditions": len(pairs),
        "matching_full_allocations": sum(row["full_allocation_hashes_match"] for row in pairs),
        "dma_result_counts": {
            board.get("board_id"): {
                value: sum(1 for row in board.get("runs", [])
                           if row.get("operation") == "DMA" and row.get("target_result") == value)
                for value in ("PASS", "FAIL", "TIMEOUT", "INCONCLUSIVE")
            }
            for board in (board_a, board_b)
        },
        "errors": errors,
        "result": "PASS" if not errors and len(pairs) == 24 else "INCONCLUSIVE",
        "pairs": pairs,
        "scope": "Comparison of offline reanalysis receipts only; DMA target failures remain reported as failures and are not converted into data-path success.",
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite derived comparison: {destination}")
    destination.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-a", type=Path, required=True)
    parser.add_argument("--board-b", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    a = reanalyze(args.board_a, args.output_dir / "reanalysis-S3-A.json", "S3-A")
    b = reanalyze(args.board_b, args.output_dir / "reanalysis-S3-B.json", "S3-B")
    comparison = compare(a, b, args.output_dir / "comparison.json")
    print(json.dumps({
        "board_a": a["result"], "board_b": b["result"],
        "comparison": comparison["result"],
        "paired_conditions": comparison["paired_conditions"],
        "matching_full_allocations": comparison["matching_full_allocations"],
        "errors": comparison["errors"],
    }, indent=2))
    return 0 if comparison["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
