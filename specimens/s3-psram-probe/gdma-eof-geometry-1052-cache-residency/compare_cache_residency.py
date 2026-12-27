#!/usr/bin/env python3
"""Compare completed cache-residency captures from the enrolled S3 pair."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

import capture_cache_residency as CAPTURE


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def load(path: Path, expected_board: str) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if (value.get("schema") != "s3-gdma-eof-geometry-1052-cache-residency-capture/1"
            or value.get("board_id") != expected_board
            or value.get("radio_initialized") is not False
            or value.get("result") != "COMPLETE_ANALYZED_MATRIX"):
        raise ValueError(f"capture is not a complete radio-off matrix for {expected_board}: {path}")
    value["_file"] = path.name
    value["_sha256"] = sha256(path)
    return value


def key_rows(receipt: dict[str, Any]) -> tuple[dict[tuple[str, int, int, int], dict[str, Any]], list[str]]:
    errors: list[str] = []
    rows: dict[tuple[str, int, int, int], dict[str, Any]] = {}
    for row in receipt.get("runs", []):
        key = (row.get("operation"), row.get("extension_bytes"),
               row.get("prefill_byte"), row.get("repeat"))
        if None in key or key in rows:
            errors.append(f"{receipt.get('board_id')}: duplicate/incomplete row key {key}")
            continue
        rows[key] = row
    expected = {
        (operation, extension, fill, repeat)
        for operation, extension, fill in CAPTURE.CONDITIONS
        for repeat in range(1, 4)
    }
    if set(rows) != expected:
        errors.append(f"{receipt.get('board_id')}: expected 24 distinct condition/repetition rows")
    for key, row in rows.items():
        if row.get("result") not in {"PASS", "FAIL"}:
            errors.append(f"{receipt.get('board_id')} {key}: capture row is {row.get('result')}")
        if key[0].startswith("DMA_"):
            if row.get("target_result") not in {"PASS", "FAIL", "TIMEOUT", "INCONCLUSIVE"}:
                errors.append(f"{receipt.get('board_id')} {key}: target result is missing")
        elif row.get("result") != "PASS":
            errors.append(f"{receipt.get('board_id')} {key}: software control failed validation")
    return rows, errors


def compare(board_a: dict[str, Any], board_b: dict[str, Any]) -> dict[str, Any]:
    a_rows, a_errors = key_rows(board_a)
    b_rows, b_errors = key_rows(board_b)
    errors = a_errors + b_errors
    pairs: list[dict[str, Any]] = []
    for key in sorted(set(a_rows) & set(b_rows)):
        a, b = a_rows[key], b_rows[key]
        evidence_equal = all(a.get(field) == b.get(field) for field in (
            "result", "target_result", "full_allocation_sha256",
            "warm_read_hex", "pre_m2c_snapshot_hex", "post_m2c_snapshot_hex",
            "pre_m2c_classification",
        ))
        if not evidence_equal:
            errors.append(f"{key}: cross-board result, allocation, or snapshot differs")
        pairs.append({
            "condition": list(key),
            "result": a.get("result"),
            "target_result": a.get("target_result"),
            "full_allocation_sha256": a.get("full_allocation_sha256"),
            "pre_m2c_classification": a.get("pre_m2c_classification"),
            "snapshots_match": evidence_equal,
        })
    result = {
        "schema": "s3-gdma-eof-geometry-1052-cache-residency-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "board_a": board_a.get("board_id"),
        "board_b": board_b.get("board_id"),
        "board_a_capture": {"file": board_a["_file"], "sha256": board_a["_sha256"]},
        "board_b_capture": {"file": board_b["_file"], "sha256": board_b["_sha256"]},
        "paired_conditions": len(pairs),
        "matching_pairs": sum(row["snapshots_match"] for row in pairs),
        "pre_m2c_classification_counts": {
            board.get("board_id"): {
                value: sum(1 for run in board.get("runs", [])
                           if run.get("pre_m2c_classification") == value)
                for value in ("stale_prefill", "matches_post_m2c", "other_pre_m2c_view",
                              "prefill_preserved", "cpu_zero_visible")
            }
            for board in (board_a, board_b)
        },
        "dma_target_result_counts": {
            board.get("board_id"): {
                value: sum(1 for run in board.get("runs", [])
                           if run.get("operation", "").startswith("DMA_")
                           and run.get("target_result") == value)
                for value in ("PASS", "FAIL", "TIMEOUT", "INCONCLUSIVE")
            }
            for board in (board_a, board_b)
        },
        "errors": errors,
        "result": "PASS" if not errors and len(pairs) == 24 else "INCONCLUSIVE",
        "pairs": pairs,
        "scope": "Receipt comparison only. DMA target status remains separate from cache-window observations; a PASS indicates matched complete analysis, not target-transfer success.",
    }
    return result


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board-a", type=Path, required=True)
    parser.add_argument("--board-b", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = compare(load(args.board_a, "S3-A"), load(args.board_b, "S3-B"))
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite comparison: {args.output}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "result": result["result"],
        "paired_conditions": result["paired_conditions"],
        "matching_pairs": result["matching_pairs"],
        "errors": result["errors"],
    }, indent=2))
    return 0 if result["result"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
