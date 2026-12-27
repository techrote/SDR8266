#!/usr/bin/env python3
"""Reanalyze and compare the paired radio-off raw-poll GDMA campaigns."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

SPECIMEN = Path(__file__).resolve().parent
ANALYZER = SPECIMEN / "analyze_gdma_poll.py"
PROFILE = "s3-spool-gdma-poll-0.1.0"
IMAGE_SHA256 = "C1196940EBF47175559D2BB07C02C8502DDFF0B5D7B860115FC7379DD9D529A9"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
CPU_PATH = "cpu_memcpy_per_frame"
GDMA_PATH = "ahb_gdma_burst32_raw_poll"
EXPECTED_PATHS = {CPU_PATH, GDMA_PATH}


class CompareError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def verify_source_manifest(receipt: dict, board_id: str) -> None:
    sources = receipt.get("source_files")
    if not isinstance(sources, dict) or not sources:
        raise CompareError(f"{board_id} build receipt has no source manifest")
    rows = []
    for name, digest in sorted(sources.items()):
        if (not isinstance(name, str) or not isinstance(digest, str) or len(digest) != 64
                or any(c not in "0123456789ABCDEF" for c in digest)):
            raise CompareError(f"{board_id} build receipt has an invalid source hash")
        rows.append(f"{name} {digest}\n")
    if sha256("".join(rows).encode("utf-8")) != receipt.get("source_manifest_sha256"):
        raise CompareError(f"{board_id} build-receipt source manifest hash mismatch")


def load_attempt(path: Path, board_id: str) -> dict:
    physical_path = path / "physical-receipt.json"
    build_path = path / "candidate-build-receipt.json"
    transcript_path = path / "serial-transcript.log"
    stored_analysis_path = path / "analysis" / "gdma-poll-analysis.json"
    for required in (physical_path, build_path, transcript_path, stored_analysis_path):
        if not required.is_file():
            raise CompareError(f"missing evidence file: {required}")

    physical = read_json(physical_path)
    build = read_json(build_path)
    stored = read_json(stored_analysis_path)
    transcript_bytes = transcript_path.read_bytes()
    transcript_hash = sha256(transcript_bytes)
    if (physical.get("schema") != "sdr8266.s3-spool-gdma-poll-physical/1"
            or physical.get("result") != "PASS"
            or physical.get("board_id") != board_id
            or physical.get("port") != PORTS[board_id]
            or physical.get("candidate_image_sha256") != IMAGE_SHA256
            or physical.get("candidate_install_verified") is not True
            or physical.get("campaign") != "PASS"
            or physical.get("restore_verified") is not True
            or physical.get("final_radio_off_preflight") is not True
            or physical.get("rf_commands_sent") is not False
            or physical.get("baseline_image_sha256") != BASELINE_SHA256
            or physical.get("transcript_sha256") != transcript_hash):
        raise CompareError(f"{board_id} physical run, restore, or transcript gates do not pass")
    if (build.get("schema") != "sdr8266.s3-spool-gdma-poll-build/1"
            or build.get("profile") != PROFILE or build.get("target") != "esp32s3"
            or build.get("image", {}).get("sha256") != IMAGE_SHA256
            or build.get("image", {}).get("bytes") != physical.get("candidate_image_bytes")
            or build.get("radio_initialization") != "absent"
            or build.get("physical_execution") != "NOT-RUN"):
        raise CompareError(f"{board_id} as-flashed build receipt does not bind the candidate")
    verify_source_manifest(build, board_id)

    stored_sha = sha256(stored_analysis_path.read_bytes())
    analysis_link = physical.get("analysis", {})
    if (stored.get("disposition") != "PASS_RAW_POLL_COMPLETION_AND_INTEGRITY"
            or stored.get("transcript", {}).get("sha256") != transcript_hash
            or stored.get("build_image_sha256") != IMAGE_SHA256
            or analysis_link.get("disposition") != stored.get("disposition")
            or analysis_link.get("transcript_sha256") != transcript_hash):
        raise CompareError(f"{board_id} stored analysis is not bound to the raw transcript")

    with tempfile.TemporaryDirectory(prefix="s3-gdma-pair-") as tmp:
        fresh_path = Path(tmp) / "analysis.json"
        completed = subprocess.run([
            sys.executable, str(ANALYZER), "--input", str(transcript_path),
            "--build-receipt", str(build_path), "--output", str(fresh_path),
        ], capture_output=True, text=True, check=False, timeout=120)
        if completed.returncode != 0 or not fresh_path.is_file():
            raise CompareError(f"{board_id} fresh transcript analysis failed: {completed.stdout}{completed.stderr}")
        fresh = read_json(fresh_path)
    for record in (stored, fresh):
        record.pop("created_utc", None)
    if stored != fresh:
        raise CompareError(f"{board_id} stored summary differs from fresh raw-log analysis")

    records = []
    for line in transcript_bytes.decode("utf-8", errors="replace").splitlines():
        if line.startswith("GDMPOLL {"):
            records.append(json.loads(line[len("GDMPOLL "):]))
    path_rows = [row for row in records if row.get("type") == "path_result"]
    if len(path_rows) != 24:
        raise CompareError(f"{board_id} raw transcript has {len(path_rows)} path results, expected 24")
    by_path = {name: [row for row in path_rows if row.get("path") == name]
               for name in EXPECTED_PATHS}
    if any(len(rows) != 12 for rows in by_path.values()):
        raise CompareError(f"{board_id} raw transcript does not contain 12 results per path")

    metrics = {}
    for name, rows in by_path.items():
        masks = [row["max_masked_cycles"] for row in rows]
        cpu_hz = {row["cpu_hz"] for row in rows}
        if len(cpu_hz) != 1:
            raise CompareError(f"{board_id} {name} used inconsistent CPU frequencies")
        hz = cpu_hz.pop()
        metrics[name] = {
            "trials": len(rows),
            "median_goodput_bytes_s": statistics.median(row["goodput_bytes_s"] for row in rows),
            "median_copy_goodput_bytes_s": statistics.median(row["copy_goodput_bytes_s"] for row in rows),
            "median_max_masked_cycles": statistics.median(masks),
            "maximum_masked_cycles": max(masks),
            "maximum_masked_ms": max(masks) * 1000.0 / hz,
        }
    gdma_rows = by_path[GDMA_PATH]
    raw_status = {
        key: sorted({row[key] for row in gdma_rows})
        for key in ("transfers", "rx_done", "rx_eof", "rx_desc_empty", "rx_errors",
                    "tx_done", "tx_eof", "tx_errors")
    }
    if any(value != [0] and key.endswith("errors") for key, value in raw_status.items()):
        raise CompareError(f"{board_id} raw GDMA error counters were nonzero")
    return {
        "board_id": board_id,
        "port": PORTS[board_id],
        "physical_receipt_sha256": sha256(physical_path.read_bytes()),
        "build_receipt_sha256": sha256(build_path.read_bytes()),
        "source_manifest_sha256": build["source_manifest_sha256"],
        "candidate_image_sha256": IMAGE_SHA256,
        "transcript_sha256": transcript_hash,
        "analysis_sha256": stored_sha,
        "restore_verified": physical["restore_verified"],
        "final_radio_off_preflight": physical["final_radio_off_preflight"],
        "metrics": metrics,
        "raw_gdma_status_per_trial": raw_status,
        "disposition": fresh["disposition"],
    }


def build_report(a: dict, b: dict) -> dict:
    if a["candidate_image_sha256"] != b["candidate_image_sha256"]:
        raise CompareError("boards did not run the identical candidate image")
    if a["source_manifest_sha256"] != b["source_manifest_sha256"]:
        raise CompareError("board build receipts do not share the same source manifest")
    path_comparison = {}
    for path in (CPU_PATH, GDMA_PATH):
        av = a["metrics"][path]
        bv = b["metrics"][path]
        path_comparison[path] = {
            "S3-A": av,
            "S3-B": bv,
            "S3-B_minus_S3-A_percent": (bv["median_goodput_bytes_s"] /
                                          av["median_goodput_bytes_s"] - 1.0) * 100.0,
        }
    return {
        "schema": "sdr8266.s3-spool-gdma-poll-pair/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "disposition": "PASS_TWO_BOARD_RAW_POLL_REPLICATION",
        "comparison_script_sha256": sha256(Path(__file__).read_bytes()),
        "analyzer_sha256": sha256(ANALYZER.read_bytes()),
        "idf": {"version": "5.5.5", "commit": "b774170ff46c393eeb5e495ea37936038d3f4f4f"},
        "candidate_image_sha256": IMAGE_SHA256,
        "baseline_image_sha256": BASELINE_SHA256,
        "boards": {"S3-A": a, "S3-B": b},
        "workload": {"bytes_per_path": 1_156_004, "trials_per_path_per_board": 12,
                     "path_rows_per_board": 24, "raw_gdma_transfers_per_trial": 137},
        "path_comparison": path_comparison,
        "scope": "Radio-off synthetic internal-to-PSRAM memory copies; not IQ acquisition, receiver capture, live spool throughput, or RF performance.",
        "failed_attempt": {
            "path": "S3-A/physical-attempt01",
            "disposition": "FAIL_NO_RUN_RESTORE_PASS",
            "cause": "The monitor connected after the one-time SAFEINFO line; INFO? repeated ready only, so safety admission stopped before RUN.",
            "baseline_restored": True,
            "runner_fix": "INFO? now repeats SAFEINFO and ready, and the host waits for both records.",
        },
    }


def render_markdown(report: dict) -> str:
    lines = [
        "# S3 raw-poll GDMA paired comparison",
        "",
        f"- Disposition: **{report['disposition']}**",
        f"- Candidate image SHA-256: `{report['candidate_image_sha256']}`",
        f"- IDF: {report['idf']['version']} / `{report['idf']['commit']}`",
        f"- Workload: {report['workload']['bytes_per_path']:,} bytes per path, 12 trials per path per board, 137 GDMA transfers per trial.",
        f"- Scope: {report['scope']}",
        "",
        "## Physical gates",
        "",
        "Both boards passed candidate install, all 24-path analysis, baseline restore, and final radio-off preflight. No RF command or Wi-Fi/PHY initialization was used.",
        "",
        "## Median path results",
        "",
        "| Path | S3-A end-to-end / copy-only | S3-B end-to-end / copy-only | B vs A | max masked window (A / B) |",
        "|---|---:|---:|---:|---:|",
    ]
    for path, values in report["path_comparison"].items():
        a = values["S3-A"]
        b = values["S3-B"]
        lines.append(
            f"| `{path}` | {a['median_goodput_bytes_s']:,.1f} / {a['median_copy_goodput_bytes_s']:,.1f} B/s | "
            f"{b['median_goodput_bytes_s']:,.1f} / {b['median_copy_goodput_bytes_s']:,.1f} B/s | "
            f"{values['S3-B_minus_S3-A_percent']:+.5f}% | "
            f"{a['maximum_masked_ms']:.3f} / {b['maximum_masked_ms']:.3f} ms |"
        )
    lines.extend([
        "",
        f"The end-to-end GDMA/CPU median goodput ratio was {report['path_comparison'][GDMA_PATH]['S3-A']['median_goodput_bytes_s'] / report['path_comparison'][CPU_PATH]['S3-A']['median_goodput_bytes_s']:.4f}× on S3-A and {report['path_comparison'][GDMA_PATH]['S3-B']['median_goodput_bytes_s'] / report['path_comparison'][CPU_PATH]['S3-B']['median_goodput_bytes_s']:.4f}× on S3-B. GDMA rows included both cache synchronization steps; copy-only rates are retained in the machine report.",
        "",
        "Every GDMA trial reported 137 transfers, RX/TX DONE and EOF counts of 137, zero DMA errors, returned descriptor ownership, idle channels, intact bytes/CRC/guards, and no intermittent terminal descriptor-empty status.",
        "",
        "## Preserved first attempt",
        "",
        "S3-A attempt01 installed the candidate but stopped before `RUN` because the USB monitor missed the startup SAFEINFO line and the `INFO?` reply did not repeat it. The candidate was restored and the final radio-off preflight passed. The handshake was corrected before the passing runs; attempt01 remains a documented runner FAIL, not a DMA result.",
        "",
        "This is a replicated synthetic PSRAM-copy capability result. It does not show an improvement to captured I/Q spooling; that requires a matched receive-path integration experiment with drop, cadence, integrity, memory-reserve, and export checks.",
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
    report = build_report(load_attempt(args.s3_a_attempt, "S3-A"),
                          load_attempt(args.s3_b_attempt, "S3-B"))
    args.output_dir.mkdir(parents=True)
    json_path = args.output_dir / "comparison.json"
    markdown_path = args.output_dir / "comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"result": report["disposition"], "json": str(json_path),
                      "markdown": str(markdown_path),
                      "comparison_script_sha256": report["comparison_script_sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
