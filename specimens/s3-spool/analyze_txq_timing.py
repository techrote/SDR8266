#!/usr/bin/env python3
"""Verify and summarize the bounded r6/r8 receive-only TX queue timing sweep."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import statistics
from pathlib import Path


SEQUENCE = (
    ("r6", "01-hybrid-r6-timing-off"),
    ("r8", "02-hybrid-r8-timing-on"),
    ("r8", "03-hybrid-r8-timing-on"),
    ("r6", "04-hybrid-r6-timing-off"),
    ("r6", "05-hybrid-r6-timing-off"),
    ("r8", "06-hybrid-r8-timing-on"),
    ("r8", "07-hybrid-r8-timing-on"),
    ("r6", "08-hybrid-r6-timing-off"),
)
EXPECTED_IMAGES = {
    "r6": "27022C8CC87A9B8F18462639F94762FE3B66001CA0EE7CD120D61CB16FBDF256",
    "r8": "2CDB4F93A133F8EB1922F704F8ADDE3957959526AB5DC3CAFDE19ADAEC1EED42",
}
EXPECTED_RESTORE_IMAGE = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def summarize(values: list[float]) -> dict:
    return {
        "count": len(values),
        "min": min(values),
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
        "max": max(values),
    }


def load_trial(root: Path, profile: str, name: str) -> dict:
    directory = root / name
    receipts = list(directory.glob("*-iqs-telemetry-experiment.json"))
    if len(receipts) != 1:
        raise ValueError(f"{name}: expected one experiment receipt, found {len(receipts)}")
    receipt_path = receipts[0]
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    stream = receipt["iqs_stream"]
    telemetry = stream["transport_telemetry"]
    expected_timing = profile == "r8"
    if receipt.get("board_id") != "S3-B" or receipt.get("rf_transmission") != "none":
        raise ValueError(f"{name}: wrong specimen or RF activity disposition")
    if receipt.get("firmware_image_sha256") != EXPECTED_IMAGES[profile]:
        raise ValueError(f"{name}: firmware image does not match {profile}")
    if receipt.get("txq_timing_telemetry") is not expected_timing:
        raise ValueError(f"{name}: timing profile declaration does not match {profile}")
    if stream.get("result") != "PASS" or not stream.get("telemetry_consistent_with_iqs"):
        raise ValueError(f"{name}: IQS or telemetry validation did not pass")
    if stream.get("duration_ms") != 4500 or stream.get("txq_capacity_bytes") != 32768:
        raise ValueError(f"{name}: capture settings do not match the fixed comparison profile")
    if stream.get("device_report", {}).get("drops") != 0 or stream.get("crc_errors") != 0:
        raise ValueError(f"{name}: frame drops or CRC errors invalidate the run")
    if not all(check.get("result") == "PASS" for check in receipt.get("idle_checks", [])):
        raise ValueError(f"{name}: radio-off startup or teardown check failed")
    if stream.get("idle_verification", {}).get("result") != "PASS":
        raise ValueError(f"{name}: final receive teardown check failed")
    if bool(telemetry.get("magic") == "IQTEL3") is not expected_timing:
        raise ValueError(f"{name}: telemetry wire format does not match {profile}")

    ordinal = int(name[:2])
    flash_path = root / f"flash-S3-B-{ordinal:02d}-{profile}.json"
    if not flash_path.is_file():
        raise ValueError(f"{name}: app-only flash receipt is missing")
    flash = json.loads(flash_path.read_text(encoding="utf-8"))
    if (flash.get("result") != "PASS" or not flash.get("rom_identity_verified")
            or not flash.get("app_write_verified") or not flash.get("post_flash_status_verified")
            or flash.get("image_sha256") != EXPECTED_IMAGES[profile]):
        raise ValueError(f"{name}: positive device or image verification is incomplete")

    iqs_path = directory / stream["artifact"]
    if (not iqs_path.is_file() or iqs_path.stat().st_size != stream["artifact_bytes"]
            or sha256(iqs_path) != stream["artifact_sha256"]):
        raise ValueError(f"{name}: IQS artifact length or hash mismatch")
    telemetry_path = directory / telemetry["artifact"]
    if (not telemetry_path.is_file() or telemetry_path.stat().st_size != telemetry["artifact_bytes"]
            or sha256(telemetry_path) != telemetry["artifact_sha256"]):
        raise ValueError(f"{name}: telemetry artifact length or hash mismatch")

    trace_info = stream["telemetry_host_read_trace"]
    trace_path = directory / trace_info["artifact"]
    if not trace_path.is_file() or trace_path.stat().st_size != trace_info["artifact_bytes"]:
        raise ValueError(f"{name}: host read trace length mismatch")
    if sha256(trace_path) != trace_info["artifact_sha256"]:
        raise ValueError(f"{name}: host read trace hash mismatch")
    trace_data = trace_path.read_bytes()
    if trace_info.get("compression") == "gzip":
        try:
            trace_data = gzip.decompress(trace_data)
        except (OSError, EOFError) as exc:
            raise ValueError(f"{name}: host read trace gzip stream is invalid") from exc
        if (len(trace_data) != trace_info.get("uncompressed_bytes")
                or hashlib.sha256(trace_data).hexdigest().upper() != trace_info.get("uncompressed_sha256")):
            raise ValueError(f"{name}: uncompressed host read trace length or hash mismatch")
    elif trace_info.get("compression") not in (None, "none"):
        raise ValueError(f"{name}: unsupported host read trace compression")
    reads = json.loads(trace_data.decode("utf-8"))
    if len(reads) != trace_info["read_calls"]:
        raise ValueError(f"{name}: host read-call count mismatch")
    binary_reads = [item["returned_bytes"] for item in reads if item.get("method") == "read"]
    if not binary_reads:
        raise ValueError(f"{name}: no host binary read calls were recorded")
    result = {
        "profile": profile,
        "directory": name,
        "firmware_sha256": receipt["firmware_image_sha256"],
        "result": stream["result"],
        "frames_received": stream["frames_received"],
        "samples_received": stream["samples_received"],
        "dropped_frames": stream["device_report"]["drops"],
        "crc_errors": stream["crc_errors"],
        "sequence_gap_events": stream["sequence_gap_events"],
        "sample_index_gap_events": stream["sample_index_gap_events"],
        "queue_high_water_bytes": telemetry["queue_high_water_bytes"],
        "framed_goodput_bytes_per_second": stream["host_framed_goodput_bytes_per_second"],
        "host_stream_wall_seconds": stream["host_stream_wall_seconds"],
        "host_read_calls": len(reads),
        "host_binary_read_size_bytes": summarize(binary_reads),
        "host_binary_read_bytes_total": sum(binary_reads),
        "telemetry_magic": telemetry["magic"],
        "pump_nonempty_calls": telemetry["pump_nonempty_calls"],
        "accepted_write_calls": telemetry["accepted_write_calls"],
        "zero_write_attempts": telemetry["zero_write_attempts"],
        "fifo_not_writable": telemetry["fifo_not_writable"],
        "total_elapsed_us": telemetry["total_elapsed_us"],
    }
    if expected_timing:
        cpu_hz = telemetry["cpu_frequency_hz"]
        work_cycles = telemetry["pump_work_cycles_total"]
        result.update(
            {
                "cpu_frequency_hz": cpu_hz,
                "fifo_interval_count": telemetry["fifo_block_count"],
                "fifo_interval_max_cycles": telemetry["fifo_block_max_cycles"],
                "fifo_interval_max_us": telemetry["fifo_block_max_cycles"] * 1_000_000 / cpu_hz,
                "fifo_interval_histogram_cycles": telemetry["fifo_block_histogram_cycles"],
                "pump_work_cycles_total": work_cycles,
                "pump_work_cycles_per_call_mean": work_cycles / telemetry["pump_nonempty_calls"],
                "pump_work_cycles_per_call_max": telemetry["pump_work_cycles_max"],
                "pump_work_histogram_cycles": telemetry["pump_work_histogram_cycles"],
                "pump_work_sampled_cpu_time_us": work_cycles * 1_000_000 / cpu_hz,
                "fifo_interval_definition": telemetry["fifo_block_interval_definition"],
            }
        )
    return result


def analyze(root: Path) -> dict:
    if not (root / "restore-S3-B-baseline.json").is_file():
        raise ValueError("baseline restore receipt is missing")
    restore = json.loads((root / "restore-S3-B-baseline.json").read_text(encoding="utf-8"))
    if (restore.get("result") != "PASS" or not restore.get("rom_identity_verified")
            or not restore.get("post_flash_status_verified")
            or restore.get("image_sha256") != EXPECTED_RESTORE_IMAGE):
        raise ValueError("final baseline restore is not positively verified")
    trials = [load_trial(root, profile, name) for profile, name in SEQUENCE]
    groups = {profile: [trial for trial in trials if trial["profile"] == profile] for profile in ("r6", "r8")}
    profile_summary = {}
    for profile, items in groups.items():
        fields = (
            "framed_goodput_bytes_per_second",
            "host_stream_wall_seconds",
            "queue_high_water_bytes",
            "pump_nonempty_calls",
            "zero_write_attempts",
            "host_read_calls",
        )
        profile_summary[profile] = {
            "run_count": len(items),
            "all_zero_drop_crc_gap": all(
                item["dropped_frames"] == item["crc_errors"] == item["sequence_gap_events"]
                == item["sample_index_gap_events"] == 0 for item in items
            ),
            "metrics": {field: summarize([float(item[field]) for item in items]) for field in fields},
            "host_binary_read_sizes": {
                "call_count": sum(int(item["host_binary_read_size_bytes"]["count"]) for item in items),
                "returned_bytes": sum(int(item["host_binary_read_bytes_total"]) for item in items),
                "mean_bytes_per_read_call": (
                    sum(int(item["host_binary_read_bytes_total"]) for item in items)
                    / sum(int(item["host_binary_read_size_bytes"]["count"]) for item in items)
                ),
                "median_of_run_medians_bytes": statistics.median(
                    float(item["host_binary_read_size_bytes"]["median"]) for item in items
                ),
            },
        }
    timed = groups["r8"]
    timing_fields = (
        "fifo_interval_count",
        "fifo_interval_max_cycles",
        "fifo_interval_max_us",
        "pump_work_cycles_per_call_mean",
        "pump_work_cycles_per_call_max",
        "pump_work_sampled_cpu_time_us",
    )
    profile_summary["r8"]["timing_metrics"] = {
        field: summarize([float(item[field]) for item in timed]) for field in timing_fields
    }
    profile_summary["r8"]["fifo_interval_histogram_cycles_total"] = [
        sum(item["fifo_interval_histogram_cycles"][index] for item in timed) for index in range(8)
    ]
    profile_summary["r8"]["pump_work_histogram_cycles_total"] = [
        sum(item["pump_work_histogram_cycles"][index] for item in timed) for index in range(8)
    ]

    pairs = []
    for left, right in ((trials[0], trials[1]), (trials[3], trials[2]),
                        (trials[4], trials[5]), (trials[7], trials[6])):
        r6, r8 = (left, right) if left["profile"] == "r6" else (right, left)
        pairs.append(
            {
                "r6_directory": r6["directory"],
                "r8_directory": r8["directory"],
                "r6_goodput_bytes_per_second": r6["framed_goodput_bytes_per_second"],
                "r8_goodput_bytes_per_second": r8["framed_goodput_bytes_per_second"],
                "r8_vs_r6_goodput_delta_percent": (
                    r8["framed_goodput_bytes_per_second"] / r6["framed_goodput_bytes_per_second"] - 1
                ) * 100,
            }
        )
    r6_metrics = profile_summary["r6"]["metrics"]
    r8_metrics = profile_summary["r8"]["metrics"]
    goodput_median_delta_percent = (
        r8_metrics["framed_goodput_bytes_per_second"]["median"]
        / r6_metrics["framed_goodput_bytes_per_second"]["median"] - 1
    ) * 100
    pump_calls_median_delta_percent = (
        r8_metrics["pump_nonempty_calls"]["median"] / r6_metrics["pump_nonempty_calls"]["median"] - 1
    ) * 100
    return {
        "schema": "s3-txq-timing-sweep-analysis/1",
        "claim_class": "PHYSICAL-RECEIVE-AND-USB-TRANSPORT",
        "board_id": "S3-B",
        "port": "COM27",
        "capture_profile": {
            "duration_ms": 4500,
            "center_mhz": 2412,
            "input_rate_hz": 16_000_000,
            "output_rate_hz": 125_000,
            "component_bits": 8,
            "queue_capacity_bytes": 32_768,
            "queue_layout": ["internal", "psram"],
            "host_transport": "USB Serial/JTAG at 2,000,000 line setting",
            "transmit": "none",
        },
        "profile_summary": profile_summary,
        "paired_goodput_comparison": pairs,
        "instrumentation_overhead_observations": {
            "framed_goodput_median_delta_percent_r8_vs_r6": goodput_median_delta_percent,
            "pump_nonempty_calls_median_delta_percent_r8_vs_r6": pump_calls_median_delta_percent,
            "queue_high_water_median_delta_bytes_r8_vs_r6": (
                r8_metrics["queue_high_water_bytes"]["median"] - r6_metrics["queue_high_water_bytes"]["median"]
            ),
            "scope": "descriptive crossover comparison on this board and host; not a universal overhead estimate",
        },
        "interpretation": [
            "All eight captures are finite receive-only runs from one S3 board and one host.",
            "The r8 FIFO interval is sampled from the first failed FIFO attempt through the next accepted write; it includes time between pump calls and is not a continuous FIFO-full duration.",
            "Pump work cycles cover sampled queue-pump work only; the accumulated total excludes cycle-counter and histogram overhead after each end sample.",
            "Ambient uncalibrated native codes are not a signal-quality, sensitivity, RF-clock calibration, or continuous-stream claim.",
            "Four crossover pairs are descriptive; this small single-board sweep does not qualify general reliability or isolate all host and scheduling effects.",
        ],
        "trials": trials,
        "baseline_restore": {
            "result": restore["result"],
            "image_sha256": restore["image_sha256"],
            "rom_identity_verified": restore["rom_identity_verified"],
            "post_flash_status_verified": restore["post_flash_status_verified"],
            "safeinfo_reply": restore["safeinfo_reply"],
        },
    }


def render_markdown(result: dict) -> str:
    summaries = result["profile_summary"]
    lines = [
        "# ESP32-S3 hybrid queue timing comparison",
        "",
        "Evidence: eight 4.5 s receive-only captures on S3-B/COM27. The queue was 16 KiB internal + 16 KiB PSRAM in both profiles; r6 used IQTEL2 without the added timing samples and r8 used IQTEL3 timing telemetry.",
        "",
        "| Profile | Runs | Drops | Goodput median (B/s) | Queue high-water median (B) |",
        "|---|---:|---:|---:|---:|",
    ]
    for profile in ("r6", "r8"):
        summary = summaries[profile]
        metrics = summary["metrics"]
        drops = sum(item["dropped_frames"] for item in result["trials"] if item["profile"] == profile)
        lines.append(
            f"| {profile} | {summary['run_count']} | {drops} | "
            f"{metrics['framed_goodput_bytes_per_second']['median']:.0f} | "
            f"{metrics['queue_high_water_bytes']['median']:.0f} |"
        )
    timing = summaries["r8"]["timing_metrics"]
    lines.extend(
        [
            "",
            "## Timing telemetry (r8)",
            "",
            f"- Sampled failed-attempt-to-next-accept interval: median of run maxima {timing['fifo_interval_max_us']['median']:.2f} us; range of run maxima {timing['fifo_interval_max_us']['min']:.2f}–{timing['fifo_interval_max_us']['max']:.2f} us.",
            f"- Pump work: median mean {timing['pump_work_cycles_per_call_mean']['median']:.1f} cycles per nonempty call; median per-call maximum {timing['pump_work_cycles_per_call_max']['median']:.0f} cycles.",
            f"- Mean sampled pump work sum per run: {timing['pump_work_sampled_cpu_time_us']['mean']:.0f} us over each 4.5 s capture.",
            f"- Host binary `read()` calls averaged {summaries['r6']['host_binary_read_sizes']['mean_bytes_per_read_call']:.1f} B for r6 and {summaries['r8']['host_binary_read_sizes']['mean_bytes_per_read_call']:.1f} B for r8 (median call sizes {summaries['r6']['host_binary_read_sizes']['median_of_run_medians_bytes']:.0f} B and {summaries['r8']['host_binary_read_sizes']['median_of_run_medians_bytes']:.0f} B). These calls include frame prefixes, headers, payloads, CRCs and telemetry reads; they are not USB packet sizes.",
            f"- Adding timing telemetry changed median framed goodput by {result['instrumentation_overhead_observations']['framed_goodput_median_delta_percent_r8_vs_r6']:+.3f}% and median nonempty pump calls by {result['instrumentation_overhead_observations']['pump_nonempty_calls_median_delta_percent_r8_vs_r6']:+.2f}%; queue high-water median changed by {result['instrumentation_overhead_observations']['queue_high_water_median_delta_bytes_r8_vs_r6']:+.0f} bytes.",
            "- The interval includes time between pump calls. Pump-work samples stop before timing histogram updates; instrumentation overhead is therefore not fully included in pump-work totals.",
            "",
            "## Scope",
            "",
            "All captures had zero frame drops, CRC errors and sequence/sample-index gaps; all final radio-off checks passed. This single-board, single-host finite-capture comparison does not establish calibrated RF quality, continuous-stream reliability or general performance across devices.",
            "",
            f"S3-B was restored to baseline `{result['baseline_restore']['image_sha256']}` and verified radio-off.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.evidence_root)
    json_path = args.evidence_root / "timing-sweep-analysis.json"
    markdown_path = args.evidence_root / "timing-sweep-analysis.md"
    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(result), encoding="utf-8")
    print(markdown_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
