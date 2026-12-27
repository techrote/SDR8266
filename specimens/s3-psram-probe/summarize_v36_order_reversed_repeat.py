#!/usr/bin/env python3
"""Validate and summarize the 2026-12-03 v3.6 order-reversed pair."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence/physical/auxiliary/s3-psram-copybench-20261203-v3.6-order-reversed-repeat"
IMAGE_SHA256 = "443F7CA233CD0C340CAA99EB7A78788FAE07CC0FBFEB4B40D4F6A48C198BA13B"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
PROFILE = (
    "s3-quad-psram-copybench-3.6.0-rx-null-extmem-phasecycle-gap32-source1-rotate8-"
    "origin24-selective-channelreset-backlog4-control"
)
EXPECTED = {
    "tx-first/selective-reset-TX": ("TX", 1755, 655, 1754),
    "rx-second/selective-reset-RX": ("RX", 2854, 1754, 2853),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def inspect_arm(relative: str, expected: tuple[str, int, int, int]) -> dict[str, Any]:
    arm = EVIDENCE / relative
    channel, attempt, operation, callbacks = expected
    benchmark_path = arm / "copy-benchmark.json"
    build_path = arm / "build-receipt.json"
    flash_path = arm / "flash-copybench-S3-B.json"
    restore_path = arm / "restore-S3-B-baseline.json"
    binary_path = arm / "firmware.bin"
    benchmark = read_json(benchmark_path)
    build = read_json(build_path)
    flash = read_json(flash_path)
    restore = read_json(restore_path)
    baseline = benchmark["trials"][0]
    timeout = benchmark["expected_boundary_timeout_record"]
    snapshot = timeout["gdma_snapshot"]
    reset_records = benchmark["dma_channel_resets"]
    flash_sha = sha256(binary_path)

    require(build.get("profile") == PROFILE, f"{relative}: unexpected build profile")
    require(build.get("sha256") == IMAGE_SHA256 and flash_sha == IMAGE_SHA256,
            f"{relative}: build or staged image hash mismatch")
    require(build.get("bytes") == 213152 and build.get("radio_initialization") == "absent",
            f"{relative}: build size/radio identity mismatch")
    require(benchmark.get("build_receipt_sha256") == sha256(build_path),
            f"{relative}: benchmark does not bind its build receipt")
    require(flash.get("result") == "PASS" and flash.get("board_id") == "S3-B"
            and flash.get("port") == "COM27" and flash.get("image_sha256") == IMAGE_SHA256
            and flash.get("rom_identity_verified") is True
            and flash.get("app_write_verified") is True
            and flash.get("post_flash_status_verified") is True,
            f"{relative}: candidate flash receipt is not a verified S3-B app write")
    require(benchmark.get("board_id") == "S3-B" and benchmark.get("port") == "COM27"
            and benchmark.get("image_sha256") == IMAGE_SHA256
            and benchmark.get("mode") == "phasecycle-gap32-source1-rotate8-1084"
            and benchmark.get("selected_reset_channel") == channel
            and benchmark.get("result") == "INCONCLUSIVE"
            and benchmark.get("copy_integrity_result") == "INCONCLUSIVE"
            and benchmark.get("selective_reset_disposition") == f"STALLED_AT_ATTEMPT_{attempt}",
            f"{relative}: benchmark identity or disposition mismatch")
    require(benchmark["setup"].get("radio_initialized") is False
            and benchmark.get("safeinfo_before", "").startswith("SAFEINFO radio=off")
            and benchmark.get("safeinfo_after", "").startswith("SAFEINFO radio=off"),
            f"{relative}: radio-off state was not verified")
    require(baseline.get("result") == "PASS" and baseline.get("operations") == 1099
            and baseline.get("bytes") == 1156004 and baseline.get("expected_crc32") == "76505282"
            and baseline.get("actual_crc32") == "76505282" and baseline.get("data_errors") == 0
            and baseline.get("guards_ok") is True and baseline.get("radio_initialized") is False,
            f"{relative}: baseline did not pass its copy/guard checks")
    require(timeout.get("stage") == "dma_completion_timeout"
            and timeout.get("operation_index") == operation
            and snapshot.get("rx_start_attempt_count") == attempt
            and snapshot.get("rx_normal_eof_count") == callbacks
            and snapshot.get("tx_eof_count") == callbacks
            and snapshot.get("rx_descriptor_error_count") == 0
            and snapshot.get("tx_descriptor_error_count") == 0
            and snapshot.get("rx_start_failure_count") == 0
            and snapshot.get("tx_start_failure_count") == 0
            and snapshot.get("rx_pending_raw_intr_status") == 0x21
            and snapshot.get("tx_pending_raw_intr_status") == 0x09
            and snapshot.get("rx_pending_masked_intr_status") == 0
            and snapshot.get("tx_pending_masked_intr_status") == 0
            and snapshot.get("fsm_state") == 3,
            f"{relative}: timeout signature does not match the preregistered repeat")
    require(len(reset_records) == 1 and reset_records[0].get("selected_channel") == channel
            and reset_records[0].get("result") == "PASS"
            and reset_records[0].get("radio_initialized") is False,
            f"{relative}: selected-channel reset receipt mismatch")
    require(restore.get("result") == "PASS" and restore.get("board_id") == "S3-B"
            and restore.get("port") == "COM27" and restore.get("image_sha256") == BASELINE_SHA256
            and restore.get("safeinfo_reply", "").startswith("SAFEINFO radio=off"),
            f"{relative}: IQTEL2 baseline restoration/radio-off verification failed")

    return {
        "arm": relative,
        "selected_reset_channel": channel,
        "candidate_sha256": flash_sha,
        "build_receipt_sha256": sha256(build_path),
        "flash_receipt_sha256": sha256(flash_path),
        "benchmark_receipt_sha256": sha256(benchmark_path),
        "uart_transcript_sha256": sha256(arm / "copy-benchmark.uart.jsonl"),
        "restore_receipt_sha256": sha256(restore_path),
        "baseline": {
            "operations": baseline["operations"],
            "bytes": baseline["bytes"],
            "elapsed_us": baseline["elapsed_us"],
            "bytes_per_second": baseline["bytes_per_second"],
            "crc32": baseline["actual_crc32"],
            "guards_ok": baseline["guards_ok"],
        },
        "timeout": {
            "global_attempt": attempt,
            "operation_index": operation,
            "completed_callbacks": callbacks,
            "rx_eof": snapshot["rx_normal_eof_count"],
            "tx_eof": snapshot["tx_eof_count"],
            "rx_pending_raw": f"0x{snapshot['rx_pending_raw_intr_status']:02X}",
            "tx_pending_raw": f"0x{snapshot['tx_pending_raw_intr_status']:02X}",
            "fsm_state": snapshot["fsm_state"],
            "copy_integrity": "INCONCLUSIVE",
        },
        "candidate_flash": "PASS",
        "restore": "PASS",
        "radio_before_after": "OFF",
    }


def render(report: dict[str, Any]) -> str:
    lines = [
        "# v3.6 order-reversed repeat summary — 2026-12-03",
        "",
        "Machine-checked paired receipts for the radio-off selective-reset repeat on S3-B / COM27.",
        "",
        f"- Candidate image: 213,152 bytes, SHA-256 `{report['image_sha256']}`.",
        f"- Baseline restore image SHA-256: `{report['baseline_image_sha256']}`.",
        "- Both baseline trials passed 1,099 operations, 1,156,004 bytes, CRC32 `76505282`, and guards.",
        "- Both candidate installs and app-only restores passed; radio-off SAFEINFO was verified before and after.",
        "- Mapped-copy integrity is **INCONCLUSIVE** in both arms.",
        "",
        "| Run order | Selected reset | Baseline throughput | Timeout attempt / operation | Completed callbacks | Outcome |",
        "|---|---|---:|---|---:|---|",
    ]
    for run in report["arms"]:
        label = "TX first" if run["selected_reset_channel"] == "TX" else "RX second"
        timeout = run["timeout"]
        lines.append(
            f"| {label} | {run['selected_reset_channel']} | {run['baseline']['bytes_per_second']:,} B/s | "
            f"{timeout['global_attempt']:,} / {timeout['operation_index']:,} | "
            f"{timeout['completed_callbacks']:,} | {timeout['copy_integrity']} |"
        )
    lines.extend([
        "",
        "TX-only reset stalled at its unreset RX boundary (attempt 1,755 / operation 655). "
        "RX-only reset crossed the unreset TX boundary at attempt 1,755 and stalled at the selected RX boundary "
        "(attempt 2,854 / operation 1,754). Both timeout snapshots had matching RX/TX EOF totals, no descriptor or "
        "start errors, raw pending status RX/TX `0x21`/`0x09`, zero masks, and FSM state 3.",
        "",
        "The repeat reproduces the directional association under reversed run order on one S3-B schedule. It does "
        "not establish reset causality, independent hardware channel age, a general GDMA limit, or SDR reception.",
        "",
        "## Hash-bound raw receipts",
        "",
    ])
    for run in report["arms"]:
        lines.extend([
            f"### {run['selected_reset_channel']} — `{run['arm']}`",
            "",
            f"- Build: `{run['build_receipt_sha256']}`; flash: `{run['flash_receipt_sha256']}`.",
            f"- Benchmark: `{run['benchmark_receipt_sha256']}`; UART: `{run['uart_transcript_sha256']}`.",
            f"- Restore: `{run['restore_receipt_sha256']}`.",
            "",
        ])
    return "\n".join(lines)


def main() -> int:
    arms = [inspect_arm(relative, expected) for relative, expected in EXPECTED.items()]
    build_hashes = {arm["build_receipt_sha256"] for arm in arms}
    image_hashes = {arm["candidate_sha256"] for arm in arms}
    require(len(build_hashes) == 1 and len(image_hashes) == 1,
            "the two arms do not use the same build receipt and image")
    report = {
        "schema": "sdr8266.s3-v36-order-reversed-repeat.v1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "board_id": "S3-B",
        "port": "COM27",
        "image_sha256": IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "radio_initialization": "absent",
        "arms": arms,
        "disposition": "INCONCLUSIVE",
        "interpretation": (
            "The repeated directional association is scoped to one S3-B schedule and does not prove reset causality."
        ),
    }
    json_path = EVIDENCE / "order-reversed-repeat-summary.json"
    markdown_path = EVIDENCE / "order-reversed-repeat-summary.md"
    require(not json_path.exists() and not markdown_path.exists(),
            "summary output already exists; inspect it before replacing")
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render(report), encoding="utf-8")
    print(json.dumps({
        "json": json_path.relative_to(ROOT).as_posix(),
        "markdown": markdown_path.relative_to(ROOT).as_posix(),
        "arms": len(arms),
        "disposition": report["disposition"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
