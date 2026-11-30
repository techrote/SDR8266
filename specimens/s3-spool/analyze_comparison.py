#!/usr/bin/env python3
"""Validate and summarize the frozen S3 live-stream / PSRAM-spool run order."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SPOOL_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SPOOL_ROOT / "host"))
import envelope as ENV  # noqa: E402

PHYSICAL_ROOT = Path("evidence/physical/auxiliary/s3-spool-20261130")
IMAGE_SHA256 = "A3168167820BE9CB2C387A7C4DB43A0D0ACED4CE5622E08926E2B699E8CAC697"
COMPARISON_ORDER = (
    ("comparison-01-stream", "stream"),
    ("comparison-02-spool", "spool"),
    ("comparison-03-spool", "spool"),
    ("comparison-04-stream", "stream"),
    ("comparison-05-stream", "stream"),
    ("comparison-06-spool", "spool"),
)


class AnalysisError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verified_artifact(directory: Path, name: str, expected: str) -> bytes:
    path = directory / name
    if not path.is_file():
        raise AnalysisError(f"missing capture artifact: {path}")
    data = path.read_bytes()
    if sha256(data) != expected.upper():
        raise AnalysisError(f"artifact hash mismatch: {path}")
    return data


def parse_admission(line: str) -> dict[str, int]:
    match = re.fullmatch(
        r"SPOOL ADMITTED free_before=(\d+) largest_before=(\d+) free_after=(\d+) "
        r"spool_bytes=(\d+) min_free=(\d+)", line
    )
    if not match:
        raise AnalysisError("missing or malformed SPOOL ADMITTED memory report")
    keys = ("free_before_bytes", "largest_before_bytes", "free_after_bytes",
            "spool_bytes", "minimum_free_bytes")
    return dict(zip(keys, map(int, match.groups())))


def load_spool(directory: Path, run_name: str) -> dict[str, Any]:
    receipt_path = directory / "receipt.json"
    receipt = load_json(receipt_path)
    if receipt.get("schema") != "s3-psram-spool-capture/1" or receipt.get("result") != "PASS":
        raise AnalysisError(f"{run_name} spool receipt is not a PASS")
    if receipt.get("candidate_sha256") != IMAGE_SHA256 or receipt.get("board_id") != "S3-B":
        raise AnalysisError(f"{run_name} spool image or board identity mismatch")
    capture_id = receipt.get("capture_id")
    start_line = next((line for line in receipt.get("capture_lines", [])
                       if line.startswith("SPOOL CAPTURE_STARTED ")), None)
    ready_line = receipt.get("readiness_line")
    begin_line = next((line for line in receipt.get("serial_transcript", [])
                       if line.startswith("SPOOL_EXPORT_BEGIN ")), None)
    if not start_line or not ready_line or not begin_line:
        raise AnalysisError(f"{run_name} is missing a capture/export handshake line")
    spool_meta = receipt.get("spool_file", {})
    spool_body = verified_artifact(directory, spool_meta.get("name", ""), spool_meta.get("sha256", ""))
    decoded = ENV.decode_export(
        start_line=start_line,
        safeinfo_line=receipt["after_capture_safeinfo"],
        readiness_line=ready_line,
        begin_line=begin_line,
        body=spool_body,
        expected_capture_id=capture_id,
    )
    raw_meta = receipt.get("iqs_file", {})
    raw_iqs = verified_artifact(directory, raw_meta.get("name", ""), raw_meta.get("sha256", ""))
    if raw_iqs != decoded.raw_iqs_stream:
        raise AnalysisError(f"{run_name} raw IQS artifact differs from the decoded spool payload")
    admission = parse_admission(receipt["capture_lines"][0])
    capture = receipt["capture"]
    if (capture["frames"] != decoded.header.frame_count
            or capture["complex_samples"] != decoded.header.sample_count
            or capture["raw_iqs_bytes"] != len(raw_iqs)):
        raise AnalysisError(f"{run_name} spool receipt counters disagree with decoded frames")
    if capture["overflow_count"] or capture["drop_count"] or capture["guard_flags"] != 7:
        raise AnalysisError(f"{run_name} spool gate counters/guards are invalid")
    export_seconds = float(receipt["export_host_elapsed_s"])
    return {
        "run": run_name,
        "mode": "spool",
        "result": "PASS",
        "capture_id": capture_id,
        "firmware_sha256": receipt["candidate_sha256"],
        "frame_count": capture["frames"],
        "complex_samples": capture["complex_samples"],
        "sample_rate_nominal_hz": capture["input_rate_hz"] // capture["decimation"],
        "device_capture_elapsed_us": capture["duration_us"],
        "drops": capture["drop_count"],
        "overflow_count": capture["overflow_count"],
        "crc32": capture["stream_crc32"],
        "raw_iqs_bytes": len(raw_iqs),
        "export_bytes": len(spool_body),
        "host_capture_elapsed_s": receipt["capture_host_elapsed_s"],
        "host_export_elapsed_s": export_seconds,
        "host_export_bytes_per_second": len(spool_body) / export_seconds if export_seconds else None,
        "psram_admission": admission,
        "radio_off_final": receipt["final_safeinfo"] == ENV.SAFEINFO_LINE,
        "receipt": (PHYSICAL_ROOT / run_name / "receipt.json").as_posix(),
        "spool_sha256": spool_meta["sha256"],
        "iqs_sha256": raw_meta["sha256"],
    }


def load_stream(directory: Path, run_name: str) -> dict[str, Any]:
    receipt_path = directory / "com27-iqs-telemetry-experiment.json"
    receipt = load_json(receipt_path)
    stream = receipt.get("iqs_stream", {})
    telemetry = stream.get("transport_telemetry", {})
    if receipt.get("schema") != "s3-rabbit-hole-iqs-telemetry-experiment/1":
        raise AnalysisError(f"{run_name} stream receipt schema mismatch")
    if receipt.get("firmware_image_sha256") != IMAGE_SHA256 or receipt.get("board_id") != "S3-B":
        raise AnalysisError(f"{run_name} stream image or board identity mismatch")
    if not stream.get("idle_verification", {}).get("result") == "PASS":
        raise AnalysisError(f"{run_name} stream did not verify safe idle")
    if not stream.get("telemetry_consistent_with_iqs") or not telemetry.get("complete"):
        raise AnalysisError(f"{run_name} IQTEL2 did not reconcile with the live IQS output")
    if not stream.get("firmware_image_sha256_supplied") == IMAGE_SHA256:
        raise AnalysisError(f"{run_name} stream image SHA receipt mismatch")
    raw = verified_artifact(directory, stream["artifact"], stream["artifact_sha256"])
    tel = verified_artifact(directory, telemetry["artifact"], telemetry["artifact_sha256"])
    if len(raw) != stream["artifact_bytes"] or len(tel) != telemetry["artifact_bytes"]:
        raise AnalysisError(f"{run_name} stream artifact byte count mismatch")
    return {
        "run": run_name,
        "mode": "stream",
        "result": stream["result"],
        "firmware_sha256": receipt["firmware_image_sha256"],
        "frame_count": stream["frames_received"],
        "complex_samples": stream["samples_received"],
        "sample_rate_nominal_hz": stream["output_rate_hz"],
        "device_capture_elapsed_us": stream["device_report"]["elapsed_us"],
        "drops": stream["device_report"]["drops"],
        "sequence_gaps": stream["sequence_gap_events"],
        "sample_index_gaps": stream["sample_index_gap_events"],
        "crc_errors": stream["crc_errors"],
        "queue_high_water_bytes": telemetry["queue_high_water_bytes"],
        "queue_capacity_bytes": telemetry["queue_capacity_bytes"],
        "host_stream_wall_s": stream["host_stream_wall_seconds"],
        "host_framed_goodput_bytes_per_second": stream["host_framed_goodput_bytes_per_second"],
        "accepted_bytes": telemetry["accepted_bytes"],
        "telemetry_frames_dropped": telemetry["frames_dropped"],
        "radio_off_final": stream["idle_verification"]["result"] == "PASS",
        "receipt": (PHYSICAL_ROOT / run_name / receipt_path.name).as_posix(),
        "iqs_sha256": stream["artifact_sha256"],
        "iqtel_sha256": telemetry["artifact_sha256"],
    }


def analyze(output: Path) -> dict[str, Any]:
    runs: list[dict[str, Any]] = []
    for run_name, mode in COMPARISON_ORDER:
        directory = ROOT / PHYSICAL_ROOT / run_name
        runs.append(load_stream(directory, run_name) if mode == "stream" else load_spool(directory, run_name))

    pairs = []
    for index in range(3):
        first, second = runs[index * 2:index * 2 + 2]
        stream = first if first["mode"] == "stream" else second
        spool = first if first["mode"] == "spool" else second
        pairs.append({
            "pair": index + 1,
            "order": [first["mode"], second["mode"]],
            "stream_result": stream["result"],
            "stream_drops": stream["drops"],
            "stream_queue_high_water_bytes": stream["queue_high_water_bytes"],
            "spool_result": spool["result"],
            "spool_drops": spool["drops"],
            "spool_frames": spool["frame_count"],
            "spool_samples": spool["complex_samples"],
        })

    stream_runs = [run for run in runs if run["mode"] == "stream"]
    spool_runs = [run for run in runs if run["mode"] == "spool"]
    flash_path = ROOT / PHYSICAL_ROOT / "flash-S3-B-spool-comparison.json"
    restore_path = ROOT / PHYSICAL_ROOT / "restore-S3-B-baseline-after-comparison.json"
    flash = load_json(flash_path)
    restore = load_json(restore_path)
    if flash.get("result") != "PASS" or flash.get("image_sha256") != IMAGE_SHA256:
        raise AnalysisError("spool candidate app-only installation receipt did not pass")
    if restore.get("result") != "PASS" or restore.get("image_sha256") != (
        "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
    ):
        raise AnalysisError("qualified baseline restore receipt did not pass")

    return {
        "schema": "s3-psram-spool-comparison/1",
        "experiment": "S3-PSRAM-SPOOL-001",
        "board_id": "S3-B",
        "firmware_sha256": IMAGE_SHA256,
        "capture_order": [mode for _, mode in COMPARISON_ORDER],
        "pair_order": [["stream", "spool"], ["spool", "stream"], ["stream", "spool"]],
        "comparison_result": "INCONCLUSIVE",
        "comparison_scope": "descriptive finite capture and USB delivery comparison; ambient RF, no fixed source, no signal-level claims",
        "summary": {
            "stream_passes": sum(run["result"] == "PASS" for run in stream_runs),
            "stream_runs": len(stream_runs),
            "stream_zero_drop_runs": sum(run["drops"] == 0 for run in stream_runs),
            "stream_drop_total": sum(run["drops"] for run in stream_runs),
            "stream_queue_high_water_bytes": [run["queue_high_water_bytes"] for run in stream_runs],
            "spool_passes": sum(run["result"] == "PASS" for run in spool_runs),
            "spool_runs": len(spool_runs),
            "spool_zero_drop_runs": sum(run["drops"] == 0 for run in spool_runs),
            "spool_drop_total": sum(run["drops"] for run in spool_runs),
            "spool_complex_samples_range": [
                min(run["complex_samples"] for run in spool_runs),
                max(run["complex_samples"] for run in spool_runs),
            ],
            "spool_device_capture_duration_us_range": [
                min(run["device_capture_elapsed_us"] for run in spool_runs),
                max(run["device_capture_elapsed_us"] for run in spool_runs),
            ],
            "spool_export_elapsed_s": [run["host_export_elapsed_s"] for run in spool_runs],
            "spool_export_bytes_per_second": [run["host_export_bytes_per_second"] for run in spool_runs],
        },
        "pair_results": pairs,
        "runs": runs,
        "conclusion": (
            "PSRAM spool capture/export passed all three finite runs with zero frame loss, "
            "matching counts and verified guards/off state. Live streaming passed two of three; "
            "one run reported two dropped frames while the 16 KiB queue reached 16,384 bytes. "
            "The other live runs had zero drops and queue high-water of 15,900 and 14,716 bytes. "
            "This small ambient-RF sample establishes a working spool path and an observed live-queue "
            "failure mode, but does not establish a statistically reliable improvement or identical RF input."
        ),
        "limits": [
            "Only three runs per mode; this is a pilot, not a reliability qualification.",
            "Ambient RF was not a fixed or repeatable source, so raw samples are not pairwise identical.",
            "No calibrated RF amplitude, sensitivity, bandwidth, sample-clock accuracy or signal quality was measured.",
            "Spool export throughput is measured after capture while the radio is off; it is not continuous RX throughput.",
            "The physical gates cover S3-B only; S3-A remains the qualified baseline control.",
        ],
        "deployment": {
            "candidate_flash_receipt": (PHYSICAL_ROOT / "flash-S3-B-spool-comparison.json").as_posix(),
            "baseline_restore_receipt": (PHYSICAL_ROOT / "restore-S3-B-baseline-after-comparison.json").as_posix(),
            "baseline_image_sha256": restore["image_sha256"],
            "baseline_status": restore["safeinfo_reply"],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / PHYSICAL_ROOT / "comparison-summary.json",
        help="new summary JSON path",
    )
    args = parser.parse_args()
    if args.output.exists():
        raise AnalysisError(f"refusing to overwrite existing summary: {args.output}")
    summary = analyze(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"result": summary["comparison_result"], "summary": summary["summary"],
                      "output": args.output.relative_to(ROOT).as_posix()}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
