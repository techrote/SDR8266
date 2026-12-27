#!/usr/bin/env python3
"""Validate radio-off copy-crossover device logs and build receipts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
from typing import Any

from fixture import (
    DATA_BYTES,
    FINAL_FRAME_BYTES,
    FRAME_COUNT,
    FULL_FRAME_COUNT,
    GROUP_BYTES,
    GROUP_COUNT,
    PATHS,
    PATH_ORDERS,
    PATH_CPU,
    PATH_GDMA_FRAME,
    PATH_GDMA_BATCH,
    STAGED_FULL_FRAMES,
    TAIL_BYTES,
    expected_crc32,
)

PREFIX = "COPYBENCH "
PROFILE = "s3-spool-copy-crossover-0.1.0"
EXPECTED_CRC = f"{expected_crc32():08X}"


class ValidationError(ValueError):
    """The input log or receipt contradicts the specimen contract."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def parse_device_log(text: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.startswith(PREFIX):
            continue
        payload = line[len(PREFIX):]
        if not payload.startswith("{"):
            continue
        try:
            row = json.loads(payload)
        except json.JSONDecodeError as error:
            raise ValidationError(f"line {line_number}: malformed COPYBENCH JSON: {error}") from error
        if not isinstance(row, dict):
            raise ValidationError(f"line {line_number}: COPYBENCH JSON must be an object")
        records.append(row)
    return records


def _latency(row: dict[str, Any], name: str, count: int) -> None:
    sample = row.get("latency_cycles", {}).get(name)
    require(isinstance(sample, dict), f"missing {name} latency summary")
    require(sample.get("count") == count, f"{name} latency count mismatch")
    median = sample.get("median_cycles")
    p95 = sample.get("p95_cycles")
    maximum = sample.get("max_cycles")
    require(all(type(value) is int and value >= 0 for value in (median, p95, maximum)),
            f"invalid {name} latency values")
    require(median <= p95 <= maximum, f"{name} latency quantiles are not ordered")
    if count:
        require(maximum > 0, f"{name} latency maximum is zero")


def _validate_path_metrics(row: dict[str, Any]) -> None:
    path = row["path"]
    require(row.get("data_bytes") == DATA_BYTES, f"{path}: copy byte count mismatch")
    require(row.get("full_frames") == FULL_FRAME_COUNT
            and row.get("final_frame_bytes") == FINAL_FRAME_BYTES
            and row.get("frame_count") == FRAME_COUNT,
            f"{path}: frame workload mismatch")
    require(row.get("cpu_mhz") == 240, f"{path}: CPU frequency is not the pinned 240 MHz")
    elapsed = row.get("elapsed_us")
    throughput = row.get("bytes_per_second")
    require(type(elapsed) is int and elapsed > 0, f"{path}: invalid elapsed time")
    require(type(throughput) is int and throughput == DATA_BYTES * 1_000_000 // elapsed,
            f"{path}: throughput does not match bytes/elapsed")
    for field in (
        "fixture_generation_us", "cpu_copy_cycles", "stage_copy_cycles", "tail_stage_cycles",
        "dma_submission_cycles", "dma_callback_latency_cycles",
        "dma_completion_after_return_cycles", "dma_completion_after_return_us",
        "dma_task_wait_us", "driver_install_us", "driver_uninstall_us",
        "internal_free_before", "internal_largest_before", "internal_free_after_install",
        "internal_largest_after_install", "internal_free_after_uninstall", "psram_free_before",
        "psram_largest_before", "psram_free_after", "psram_largest_after",
    ):
        require(type(row.get(field)) is int and row[field] >= 0, f"{path}: invalid metric {field}")
    require(row.get("content_mismatches") == 0 and row.get("frame_crc_mismatches") == 0,
            f"{path}: content or frame CRC errors were reported")
    require(row.get("expected_crc32") == EXPECTED_CRC
            and row.get("actual_crc32") == EXPECTED_CRC
            and row.get("crc_match") is True,
            f"{path}: whole-stream CRC does not match the independent fixture")
    require(row.get("leading_guard_ok") is True and row.get("trailing_guard_ok") is True,
            f"{path}: destination guard failed")
    require(row.get("callbacks_ok") is True and row.get("result") == "PASS",
            f"{path}: callback or target disposition failed")

    if path == PATH_CPU:
        require(row.get("cpu_copy_count") == FRAME_COUNT and row.get("dma_copy_count") == 0
                and row.get("stage_copy_count") == 0 and row.get("tail_stage_copy_count") == 0
                and row.get("tail_stage_bytes") == 0 and row.get("dma_burst_bytes") == 0,
                "CPU path operation accounting mismatch")
        require(row.get("dma_submission_cycles") == 0 and row.get("dma_callback_latency_cycles") == 0
                and row.get("driver_install_us") == 0 and row.get("driver_uninstall_us") == 0,
                "CPU path unexpectedly installed or used GDMA")
        _latency(row, "frame_copy", FRAME_COUNT)
        _latency(row, "batch_dma", 0)
        _latency(row, "stage_group", 0)
        _latency(row, "tail_stage", 0)
        _latency(row, "tail_cpu", 0)
    elif path == PATH_GDMA_FRAME:
        require(row.get("cpu_copy_count") == 0 and row.get("dma_copy_count") == FRAME_COUNT
                and row.get("stage_copy_count") == 0 and row.get("tail_stage_copy_count") == 0
                and row.get("tail_stage_bytes") == 0 and row.get("dma_burst_bytes") == 0,
                "per-frame GDMA operation accounting mismatch")
        require(row.get("dma_submission_cycles", 0) > 0
                and row.get("dma_callback_latency_cycles", 0) > 0,
                "per-frame GDMA submission/completion metrics are missing")
        _latency(row, "frame_copy", FRAME_COUNT)
        _latency(row, "batch_dma", 0)
        _latency(row, "stage_group", 0)
        _latency(row, "tail_stage", 0)
        _latency(row, "tail_cpu", 0)
    elif path == PATH_GDMA_BATCH:
        require(row.get("cpu_copy_count") == 1 and row.get("dma_copy_count") == GROUP_COUNT
                and row.get("dma_burst_bytes") == 32
                and row.get("stage_copy_count") == STAGED_FULL_FRAMES
                and row.get("stage_bytes") == STAGED_FULL_FRAMES * 1052,
                "batched GDMA/staging/tail operation accounting mismatch")
        require(row.get("stage_copy_cycles", 0) > 0
                and row.get("dma_submission_cycles", 0) > 0
                and row.get("dma_callback_latency_cycles", 0) > 0,
                "batched path staging or GDMA metrics are missing")
        require(row.get("tail_stage_copy_count") == 3
                and row.get("tail_stage_bytes") == TAIL_BYTES
                and row.get("tail_stage_cycles", 0) > 0,
                "batched path tail-staging accounting mismatch")
        _latency(row, "frame_copy", 0)
        _latency(row, "batch_dma", GROUP_COUNT)
        _latency(row, "stage_group", GROUP_COUNT)
        _latency(row, "tail_stage", 3)
        _latency(row, "tail_cpu", 1)
        require(TAIL_BYTES == 3012 and GROUP_BYTES == 8416,
                "host workload constants do not match the registered plan")


def analyze_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    ready = [row for row in records if row.get("type") == "ready"]
    starts = [row for row in records if row.get("type") == "campaign_start"]
    paths = [row for row in records if row.get("type") == "path_result"]
    completes = [row for row in records if row.get("type") == "campaign_complete"]
    errors = [row for row in records if row.get("type") == "error"]
    require(ready, "no device READY record was captured")
    if errors:
        raise ValidationError(f"device reported error: {errors[0].get('where', 'unknown')}")
    for row in ready:
        require(row.get("profile") == PROFILE and row.get("radio_initialized") is False,
                "READY identity or radio-off state mismatch")
    require(len(starts) == 1, "expected exactly one campaign start record")
    start = starts[0]
    require(start.get("profile") == PROFILE and start.get("radio_initialized") is False
            and start.get("psram_initialized") is True,
            "campaign did not start in the required radio-off PSRAM state")
    require(start.get("psram_bytes", 0) >= 2 * 1024 * 1024
            and start.get("cpu_frequency_hz") == 240_000_000,
            "target memory or CPU configuration mismatch")
    require(start.get("data_bytes") == DATA_BYTES and start.get("full_frames") == FULL_FRAME_COUNT
            and start.get("final_frame_bytes") == FINAL_FRAME_BYTES
            and start.get("frame_count") == FRAME_COUNT
            and start.get("group_frames") == 8 and start.get("group_bytes") == GROUP_BYTES
            and start.get("group_count") == GROUP_COUNT and start.get("tail_bytes") == TAIL_BYTES,
            "campaign workload shape differs from the plan")
    require(start.get("expected_crc32") == EXPECTED_CRC,
            "device expected CRC differs from the independent fixture")
    require(start.get("destination_mod32") == 0 and start.get("stage_mod32") == 0,
            "destination or stage buffer is not 32-byte aligned")
    require(len(paths) == 12 * 3, f"expected 36 path results, received {len(paths)}")
    require(len(completes) == 1, "expected exactly one campaign completion record")
    complete = completes[0]
    require(complete.get("profile") == PROFILE and complete.get("radio_initialized") is False
            and complete.get("trial_count") == 12 and complete.get("path_result_count") == 36
            and complete.get("expected_crc32") == EXPECTED_CRC
            and complete.get("result") == "PASS",
            "campaign completion record does not pass the full matrix")

    by_trial: dict[int, list[dict[str, Any]]] = {}
    by_path: dict[str, list[dict[str, Any]]] = {path: [] for path in PATHS}
    position_counts = {path: [0, 0, 0] for path in PATHS}
    for row in paths:
        require(row.get("profile") == PROFILE and row.get("radio_initialized") is False
                and row.get("psram_initialized") is True,
                "path result identity or radio-off state mismatch")
        trial = row.get("trial")
        require(type(trial) is int and 1 <= trial <= 12, "invalid trial number")
        expected_order = list(PATH_ORDERS[trial - 1])
        require(row.get("path_order") == expected_order, f"trial {trial}: path order differs from counterbalanced plan")
        position = row.get("path_order_index")
        path = row.get("path")
        require(type(position) is int and 0 <= position < 3
                and path == expected_order[position], f"trial {trial}: path/order index mismatch")
        _validate_path_metrics(row)
        by_trial.setdefault(trial, []).append(row)
        by_path[path].append(row)
        position_counts[path][position] += 1
    for trial in range(1, 13):
        rows = by_trial.get(trial, [])
        require(len(rows) == 3 and {row["path"] for row in rows} == set(PATHS),
                f"trial {trial} does not contain every copy path exactly once")
    require(all(counts == [4, 4, 4] for counts in position_counts.values()),
            "the three paths are not balanced across all order positions")

    path_summaries: dict[str, Any] = {}
    for path, rows in by_path.items():
        elapsed = [row["elapsed_us"] for row in rows]
        throughput = [row["bytes_per_second"] for row in rows]
        path_summaries[path] = {
            "trials": len(rows),
            "median_elapsed_us": int(statistics.median(elapsed)),
            "p95_elapsed_us": sorted(elapsed)[(95 * len(elapsed) + 99) // 100 - 1],
            "max_elapsed_us": max(elapsed),
            "median_bytes_per_second": int(statistics.median(throughput)),
            "path_position_counts": position_counts[path],
            "per_trial": [
                {"trial": row["trial"], "elapsed_us": row["elapsed_us"],
                 "bytes_per_second": row["bytes_per_second"],
                 "fixture_generation_us": row["fixture_generation_us"],
                 "cpu_copy_cycles": row["cpu_copy_cycles"],
                 "stage_copy_cycles": row["stage_copy_cycles"],
                 "tail_stage_copy_count": row["tail_stage_copy_count"],
                 "tail_stage_bytes": row["tail_stage_bytes"],
                 "tail_stage_cycles": row["tail_stage_cycles"],
                 "dma_submission_cycles": row["dma_submission_cycles"],
                 "dma_callback_latency_cycles": row["dma_callback_latency_cycles"],
                 "dma_completion_after_return_us": row["dma_completion_after_return_us"],
                 "dma_task_wait_us": row["dma_task_wait_us"],
                 "driver_install_us": row["driver_install_us"],
                 "driver_uninstall_us": row["driver_uninstall_us"],
                 "tail_stage_latency_cycles": row["latency_cycles"]["tail_stage"],
                 "memory": {key: row[key] for key in (
                     "internal_free_before", "internal_free_after_install",
                     "internal_free_after_uninstall", "psram_free_before", "psram_free_after",
                     "internal_largest_before", "internal_largest_after_install",
                     "psram_largest_before", "psram_largest_after")},
                 "latency_cycles": row["latency_cycles"]}
                for row in sorted(rows, key=lambda item: item["trial"])
            ],
        }
    return {
        "schema": "sdr8266.s3-spool-copy-crossover-analysis/1",
        "disposition": "PASS_RECEIPTS_AND_COPY_INTEGRITY",
        "profile": PROFILE,
        "radio_initialization": "absent",
        "scope": "deterministic finite copy workload; not RF acquisition or receiver-performance evidence",
        "data_bytes": DATA_BYTES,
        "frames": {"full": FULL_FRAME_COUNT, "final_bytes": FINAL_FRAME_BYTES, "total": FRAME_COUNT},
        "expected_crc32": EXPECTED_CRC,
        "trial_count": 12,
        "path_result_count": len(paths),
        "counterbalance": {path: position_counts[path] for path in PATHS},
        "path_summaries": path_summaries,
    }


def validate_build_receipt(receipt_path: Path) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    require(receipt.get("schema") == "sdr8266.s3-spool-copy-crossover-build/1",
            "build receipt schema mismatch")
    require(receipt.get("profile") == PROFILE and receipt.get("target") == "esp32s3"
            and receipt.get("radio_initialization") == "absent"
            and receipt.get("physical_execution") == "NOT-RUN",
            "build receipt profile/scope mismatch")
    root = receipt_path.resolve().parents[3]
    source_files = receipt.get("source_files")
    require(isinstance(source_files, dict) and source_files, "build receipt has no source manifest")
    manifest = []
    for relative, digest in sorted(source_files.items()):
        path = root / relative
        require(path.is_file(), f"build source is missing: {relative}")
        actual = sha256(path)
        require(actual == digest, f"build source hash mismatch: {relative}")
        manifest.append(f"{relative} {digest}\n")
    manifest_sha = hashlib.sha256("".join(manifest).encode("utf-8")).hexdigest().upper()
    require(manifest_sha == receipt.get("source_manifest_sha256"), "source manifest digest mismatch")
    image_info = receipt.get("image", {})
    image = receipt_path.parent / image_info.get("file", "")
    require(image.is_file(), "build image is missing")
    require(image.stat().st_size == image_info.get("bytes") and sha256(image) == image_info.get("sha256"),
            "build image size or SHA-256 mismatch")
    return {"image_sha256": image_info["sha256"], "image_bytes": image_info["bytes"],
            "source_manifest_sha256": manifest_sha, "receipt_sha256": sha256(receipt_path)}


def render_markdown(report: dict[str, Any], log_sha256: str,
                    build: dict[str, Any] | None) -> str:
    lines = [
        "# S3 spool copy-crossover analysis",
        "",
        f"- Disposition: **{report['disposition']}**.",
        f"- Scope: {report['scope']}.",
        f"- Device log SHA-256: `{log_sha256}`.",
        f"- Workload: {DATA_BYTES:,} bytes; {FULL_FRAME_COUNT:,} full 1,052-byte frames plus a {FINAL_FRAME_BYTES}-byte final frame.",
        f"- Expected whole-stream CRC32: `{EXPECTED_CRC}`.",
        "- This analyzer validates the captured device log and build receipt only; physical installation, restoration, and radio-off postflight are recorded separately by the physical runner.",
    ]
    if build:
        lines.extend([f"- Candidate image: {build['image_bytes']:,} bytes, SHA-256 `{build['image_sha256']}`.",
                      f"- Build receipt SHA-256: `{build['receipt_sha256']}`."])
    lines.extend(["", "| Path | Trials | Median end-to-end time | p95 | Median end-to-end throughput | Order positions |",
                  "|---|---:|---:|---:|---:|---|"])
    for path in PATHS:
        row = report["path_summaries"][path]
        lines.append(
            f"| `{path}` | {row['trials']} | {row['median_elapsed_us']:,} µs | "
            f"{row['p95_elapsed_us']:,} µs | {row['median_bytes_per_second']:,} B/s | "
            f"{row['path_position_counts']} |"
        )
    lines.extend([
        "",
        "Per-copy latency, fixture generation, eight-frame and tail staging, GDMA submission/completion, driver install/uninstall, and internal/PSRAM heap measurements are retained per trial in the JSON report.",
        "",
        "All path orders are counterbalanced twice across 12 trials. Analyzed device logs must report all guards, frame CRCs, whole-stream CRCs, content comparisons, and completion callbacks passing. These measurements describe a deterministic memory-copy workload; they do not measure radio capture, receiver improvement, or RF timing.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="captured USB serial log")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--build-receipt", type=Path)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit(f"refusing to overwrite output directory: {args.output_dir}")
    raw = args.input.read_bytes()
    text = raw.decode("utf-8", errors="replace")
    report = analyze_records(parse_device_log(text))
    build = validate_build_receipt(args.build_receipt) if args.build_receipt else None
    report["device_log_sha256"] = hashlib.sha256(raw).hexdigest().upper()
    if build:
        report["build"] = build
    args.output_dir.mkdir(parents=True)
    json_path = args.output_dir / "copy-crossover-analysis.json"
    md_path = args.output_dir / "copy-crossover-analysis.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report, report["device_log_sha256"], build), encoding="utf-8")
    print(json.dumps({"result": report["disposition"], "json": str(json_path),
                      "markdown": str(md_path), "log_sha256": report["device_log_sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
