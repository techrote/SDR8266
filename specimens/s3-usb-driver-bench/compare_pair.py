#!/usr/bin/env python3
"""Revalidate and compare one bounded USB driver-bench run per enrolled S3."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

SPECIMEN = Path(__file__).resolve().parent
ROOT = SPECIMEN.parents[1]
sys.path.insert(0, str(SPECIMEN / "host"))
import protocol  # noqa: E402

IMAGE_SHA = "F85F7584F8B43B79393895D9A68A4856653E664B4F838E10C01DE06123520B76"
IMAGE_BYTES = 157136
BASELINE_SHA = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
EXPECTED = {"S3-A": "COM16", "S3-B": "COM27"}
FRAME_COUNT = 250
PAYLOAD_BYTES = FRAME_COUNT * 4096
WIRE_BYTES = protocol.WIRE_BYTES


class ComparisonError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes())


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def validate_attempt(path: Path, board_id: str) -> dict:
    receipt_path = path / "physical-receipt.json"
    host_path = path / "capture" / "receipt.json"
    bulk_path = path / "capture" / "usb-tx-bulk.bin"
    build_path = path / "candidate-build-receipt.json"
    preflight_path = path / "baseline-preflight.json"
    restore_path = path / "baseline-restore.json"
    final_path = path / "final-radio-off-preflight.json"
    for required in (receipt_path, host_path, bulk_path, build_path,
                     preflight_path, restore_path, final_path):
        if not required.is_file():
            raise ComparisonError(f"missing required evidence: {required}")

    physical = read_json(receipt_path)
    host = read_json(host_path)
    build = read_json(build_path)
    preflight = read_json(preflight_path)
    restore = read_json(restore_path)
    final = read_json(final_path)

    if (physical.get("schema") != "sdr8266.s3-usb-driver-bench-physical/1"
            or physical.get("result") != "PASS"
            or physical.get("board_id") != board_id
            or physical.get("port") != EXPECTED[board_id]
            or physical.get("candidate_image_sha256") != IMAGE_SHA
            or physical.get("candidate_image_bytes") != IMAGE_BYTES
            or physical.get("baseline_image_sha256") != BASELINE_SHA
            or physical.get("app_offset") != "0x10000"
            or physical.get("radio_initialization_in_candidate") != "absent"
            or physical.get("radio_rf_commands_sent") is not False
            or physical.get("host_bulk_payload_sent") is not False
            or physical.get("host_start_command_sent") is not True
            or physical.get("candidate_install_verified") is not True
            or physical.get("restore_verified") is not True
            or physical.get("final_radio_off_preflight") is not True
            or physical.get("failure") is not None
            or physical.get("restore_failure") is not None):
        raise ComparisonError(f"{board_id} physical install/capture/restore gates do not pass")

    if (build.get("schema") != "s3-usb-jtag-txbench-build/1"
            or build.get("target") != "esp32s3"
            or build.get("app_sha256") != IMAGE_SHA
            or build.get("app_bytes") != IMAGE_BYTES
            or build.get("rf_activity") != "none; app does not initialize Wi-Fi, PHY, receive, or transmit"):
        raise ComparisonError(f"{board_id} copied build receipt does not identify the radio-off candidate")
    if file_sha256(build_path) != physical.get("build_receipt_sha256"):
        raise ComparisonError(f"{board_id} physical receipt is not bound to its copied build receipt")
    if host.get("schema") != "s3-usb-jtag-txbench/1" or host.get("result") != "PASS":
        raise ComparisonError(f"{board_id} host transfer receipt is not PASS")
    if (host.get("port") != EXPECTED[board_id]
            or host.get("host_start_command_sent") is not True
            or host.get("host_start_command_bytes_accepted") != 6
            or host.get("frame_count") != FRAME_COUNT
            or host.get("payload_bytes") != PAYLOAD_BYTES
            or host.get("bulk_wire_bytes") != WIRE_BYTES
            or host.get("completion_receipt_bytes") != protocol.END.size
            or host.get("device_status") != 0
            or host.get("host_bulk_timer_start") != "BEGIN acknowledgment fully recognized by host"):
        raise ComparisonError(f"{board_id} host receipt differs from the pinned one-shot profile")
    if file_sha256(host_path) != physical.get("host_receipt", {}).get("sha256"):
        raise ComparisonError(f"{board_id} physical receipt is not bound to its host receipt")

    bulk = bulk_path.read_bytes()
    if file_sha256(bulk_path) != host.get("bulk_sha256"):
        raise ComparisonError(f"{board_id} raw bulk data hash does not match its host receipt")
    header, payload = protocol.parse_bulk(bulk)
    if (header["run_id"] != protocol.RUN_ID
            or header["frame_count"] != FRAME_COUNT
            or header["payload_bytes"] != PAYLOAD_BYTES
            or len(bulk) != WIRE_BYTES
            or sha256(payload) != host.get("payload_sha256")):
        raise ComparisonError(f"{board_id} raw bulk data fails independent frame or payload validation")

    if (preflight.get("result") != "PASS_PREFLIGHT"
            or preflight.get("port") != EXPECTED[board_id]
            or preflight.get("pre_flash_status_verified") is not True
            or preflight.get("pre_flash_capability_mode") != "baseline"):
        raise ComparisonError(f"{board_id} baseline radio-off preflight did not pass")
    if (restore.get("result") != "PASS"
            or restore.get("image_sha256") != BASELINE_SHA
            or restore.get("app_offset") != "0x10000"
            or restore.get("app_write_verified") is not True):
        raise ComparisonError(f"{board_id} baseline app-only restore did not pass")
    if (final.get("result") != "PASS_PREFLIGHT"
            or final.get("port") != EXPECTED[board_id]
            or final.get("pre_flash_status_verified") is not True
            or final.get("pre_flash_capability_mode") != "baseline"):
        raise ComparisonError(f"{board_id} final radio-off baseline preflight did not pass")

    elapsed = float(host["host_bulk_elapsed_s"])
    if elapsed <= 0:
        raise ComparisonError(f"{board_id} has a non-positive host transfer interval")
    payload_rate = PAYLOAD_BYTES / elapsed
    wire_rate = WIRE_BYTES / elapsed
    # The receipt stores elapsed seconds to 6 decimals but computes goodput
    # from the underlying nanosecond interval, so allow 0.1 B/s rounding drift.
    if (not math.isclose(payload_rate, float(host["host_payload_goodput_bytes_per_second"]), abs_tol=0.1)
            or not math.isclose(wire_rate, float(host["host_wire_goodput_bytes_per_second"]), abs_tol=0.1)):
        raise ComparisonError(f"{board_id} logged host rates do not recompute from bytes and elapsed time")

    return {
        "board_id": board_id,
        "attempt_evidence_dir": path.resolve().relative_to(ROOT).as_posix(),
        "port": EXPECTED[board_id],
        "physical_receipt_sha256": file_sha256(receipt_path),
        "host_receipt_sha256": file_sha256(host_path),
        "build_receipt_sha256": file_sha256(build_path),
        "raw_bulk_sha256": file_sha256(bulk_path),
        "payload_sha256": sha256(payload),
        "restore_receipt_sha256": file_sha256(restore_path),
        "final_preflight_receipt_sha256": file_sha256(final_path),
        "frame_count": FRAME_COUNT,
        "payload_bytes": PAYLOAD_BYTES,
        "bulk_wire_bytes": len(bulk),
        "host_bulk_elapsed_s": elapsed,
        "host_payload_goodput_bytes_per_second": payload_rate,
        "host_wire_goodput_bytes_per_second": wire_rate,
        "device_producer_us": int(host["device_producer_us"]),
        "device_write_call_us": int(host["device_write_call_us"]),
        "device_final_wait_tx_done_us": int(host["device_final_wait_tx_done_us"]),
        "completion_receipt_crc_validation": "PASS_REPORTED_BY_HOST; raw 56-byte receipt was not retained",
    }


def build_report(a: dict, b: dict) -> dict:
    if a["build_receipt_sha256"] != b["build_receipt_sha256"]:
        raise ComparisonError("boards did not use the identical build receipt")
    if a["raw_bulk_sha256"] != b["raw_bulk_sha256"] or a["payload_sha256"] != b["payload_sha256"]:
        raise ComparisonError("the deterministic USB payload differs between boards")
    metrics = (
        "host_payload_goodput_bytes_per_second",
        "host_wire_goodput_bytes_per_second",
        "host_bulk_elapsed_s",
        "device_producer_us",
        "device_write_call_us",
        "device_final_wait_tx_done_us",
    )
    delta = {name: b[name] - a[name] for name in metrics}
    delta["host_payload_goodput_percent"] = (b["host_payload_goodput_bytes_per_second"] /
                                              a["host_payload_goodput_bytes_per_second"] - 1.0) * 100.0
    return {
        "schema": "sdr8266.s3-usb-driver-bench-pair/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "disposition": "PASS_TWO_BOARD_DRIVER_USB_REPLICATION",
        "analyzer_sha256": file_sha256(Path(__file__)),
        "candidate_image_sha256": IMAGE_SHA,
        "candidate_image_bytes": IMAGE_BYTES,
        "baseline_image_sha256": BASELINE_SHA,
        "build_receipt_sha256": a["build_receipt_sha256"],
        "boards": {"S3-A": a, "S3-B": b},
        "delta_S3B_minus_S3A": delta,
        "workload": {"payload_bytes": PAYLOAD_BYTES, "bulk_wire_bytes": WIRE_BYTES,
                     "frames": FRAME_COUNT, "payload_sha256": a["payload_sha256"],
                     "bulk_sha256": a["raw_bulk_sha256"]},
        "scope": "One finite, deterministic USB Serial/JTAG driver-ring transfer per board. The host interval starts when the complete BEGIN line is recognized and ends after the final bulk byte. It includes USB/host scheduling, not RF acquisition.",
        "interpretation": "Both boards produced the same verified byte stream and nearly identical finite goodput. The measured payload rate is about half the 500 kB/s required by the nominal 250 kcomplex-pair/s, signed 8-bit I/Q profile; this is a transport observation, not a continuous-capture qualification.",
        "limitations": [
            "single finite 1,024,000-byte payload per board; no repeats or confidence interval",
            "the USB driver write-call timer includes ring backpressure while the host drains data",
            "the raw 56-byte completion receipt was CRC-validated by the host but was not retained as a separate binary artifact",
            "comparison with spool FIFO export is not strictly matched because spool timing includes command/ASCII framing and counts IQS bytes",
            "no Wi-Fi/PHY, RF receive, RF transmit, or PSRAM acquisition path was initialized",
        ],
    }


def render_markdown(report: dict) -> str:
    a = report["boards"]["S3-A"]
    b = report["boards"]["S3-B"]
    delta = report["delta_S3B_minus_S3A"]
    lines = [
        "# S3 USB driver-ring paired benchmark",
        "",
        f"- Disposition: **{report['disposition']}**.",
        f"- Candidate image SHA-256: `{report['candidate_image_sha256']}` ({report['candidate_image_bytes']:,} bytes).",
        f"- Baseline restored on both boards: `{report['baseline_image_sha256']}` at app offset `0x10000`.",
        f"- Workload: {report['workload']['payload_bytes']:,} deterministic payload bytes in {report['workload']['frames']} CRC-checked frames; both raw streams have SHA-256 `{report['workload']['bulk_sha256']}`.",
        "- Both candidate installations, payload checks, app-only restores, and final radio-off preflights passed; no RF command was issued.",
        "",
        "| Board | Host interval | Payload goodput | Wire goodput | Device producer | Final drain |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in (a, b):
        lines.append(
            f"| {row['board_id']} / {row['port']} | {row['host_bulk_elapsed_s']:.6f} s | "
            f"{row['host_payload_goodput_bytes_per_second']:,.0f} B/s | "
            f"{row['host_wire_goodput_bytes_per_second']:,.0f} B/s | "
            f"{row['device_producer_us']:,} µs | {row['device_final_wait_tx_done_us']:,} µs |"
        )
    lines.extend([
        "",
        f"S3-B payload goodput differed from S3-A by {delta['host_payload_goodput_percent']:+.5f}% ({delta['host_payload_goodput_bytes_per_second']:+.1f} B/s). Device producer and drain timings also closely matched.",
        "",
        report["interpretation"],
        "",
        "The previous low-level spool FIFO export measured about 251 kB/s apparent IQS transfer, while this driver-ring test measured about 255 kB/s deterministic payload. The apparent rates are close, but framing and timer boundaries differ, so this is not a controlled proof of a driver-ring speedup.",
        "",
        "The host parser validated the 56-byte completion record CRC and reported status 0, but the raw completion record was not saved. Exact physical receipts, host receipts, and bulk payloads are linked in the machine comparison.",
        "",
        "No continuous-I/Q guarantee follows. At the nominal 250 kcomplex-pair/s and signed 8-bit I/Q, raw payload alone would require about 500 kB/s; this finite measurement does not show that margin.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s3-a-attempt", type=Path, required=True)
    parser.add_argument("--s3-b-attempt", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        raise SystemExit(f"refusing to overwrite output directory: {args.output_dir}")
    a = validate_attempt(args.s3_a_attempt, "S3-A")
    b = validate_attempt(args.s3_b_attempt, "S3-B")
    report = build_report(a, b)
    args.output_dir.mkdir(parents=True)
    json_path = args.output_dir / "comparison.json"
    md_path = args.output_dir / "comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"result": report["disposition"], "json": str(json_path),
                      "markdown": str(md_path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
