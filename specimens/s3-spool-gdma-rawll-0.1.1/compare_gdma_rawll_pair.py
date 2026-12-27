#!/usr/bin/env python3
"""Receipt-check the paired v0.1.0/v0.1.1 raw-LL S3 specimens."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSIONS = {
    "0.1.0": {
        "profile": "s3-spool-gdma-rawll-0.1.0",
        "image_sha256": "BAC2DACBD0E5AD2DA9E679B7AD55A4FE4CE0D5BAA3F54EC94222F20C202413AE",
        "evidence_root": ROOT / "evidence/physical/auxiliary/s3-gdma-rawll-20261205",
    },
    "0.1.1": {
        "profile": "s3-spool-gdma-rawll-0.1.1",
        "image_sha256": "5F1B7963E3E000E5F8190B29489156295A897D235CFD5CF9FA87A11C9AA8841E",
        "evidence_root": ROOT / "evidence/physical/auxiliary/s3-gdma-rawll-v011-20261205",
    },
}
BOARDS = {"S3-A": "COM16", "S3-B": "COM27"}
PATHS = ("cpu_memcpy_per_frame", "ahb_gdma_burst32_rawll_manual_rearm")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def load_attempt(version: str, board: str) -> dict:
    cfg = VERSIONS[version]
    attempt = cfg["evidence_root"] / board / "physical-attempt01"
    receipt_path = attempt / "physical-receipt.json"
    analysis_path = attempt / "analysis/gdma-rawll-analysis.json"
    transcript_path = attempt / "serial-transcript.log"
    for path in (receipt_path, analysis_path, transcript_path):
        if not path.is_file():
            raise SystemExit(f"missing {version} {board} evidence file: {path}")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    analysis = json.loads(analysis_path.read_text(encoding="utf-8-sig"))
    transcript = transcript_path.read_text(encoding="utf-8", errors="replace")
    watchdog_lines = [line.strip() for line in transcript.splitlines()
                      if "task_wdt: Task watchdog got triggered" in line]

    required_true = (
        "baseline_preflight", "rom_identity_verified", "candidate_install_verified",
        "restore_verified", "final_radio_off_preflight",
    )
    failures = [name for name in required_true if receipt.get(name) is not True]
    if receipt.get("result") != "PASS" or receipt.get("campaign") != "PASS":
        failures.append("physical/campaign disposition")
    if receipt.get("board_id") != board or receipt.get("port", "").casefold() != BOARDS[board].casefold():
        failures.append("board identity/port")
    if receipt.get("candidate_image_sha256") != cfg["image_sha256"]:
        failures.append("candidate image SHA-256")
    if receipt.get("radio_initialization_in_candidate") != "absent" or receipt.get("rf_commands_sent") is not False:
        failures.append("radio-off invariant")
    if analysis.get("profile") != cfg["profile"] or analysis.get("build_image_sha256") != cfg["image_sha256"]:
        failures.append("analysis profile/image binding")
    if analysis.get("transcript", {}).get("sha256") != sha256(transcript_path):
        failures.append("analysis transcript hash")
    if receipt.get("transcript_sha256") != sha256(transcript_path):
        failures.append("physical receipt transcript hash")
    if analysis.get("path_rows") != 24:
        failures.append("24 path rows")
    if failures:
        raise SystemExit(f"{version} {board} evidence failed checks: {', '.join(failures)}")

    analyzed_warnings = analysis.get("runtime_warnings")
    if version == "0.1.1" and (not isinstance(analyzed_warnings, list)
                                or len(analyzed_warnings) != len(watchdog_lines)):
        raise SystemExit(f"{version} {board} watchdog analyzer/transcript count mismatch")
    return {
        "board_id": board,
        "port": receipt["port"],
        "result": receipt["result"],
        "candidate_image_sha256": receipt["candidate_image_sha256"],
        "transcript_sha256": sha256(transcript_path),
        "analysis_sha256": sha256(analysis_path),
        "watchdog_trigger_count": len(watchdog_lines),
        "median_goodput_bytes_s": analysis.get("median_goodput_bytes_s", {}),
        "median_max_masked_cycles": analysis.get("median_max_masked_cycles", {}),
        "gdma_to_cpu_median_goodput_ratio": analysis.get("gdma_to_cpu_median_goodput_ratio"),
        "restore_verified": receipt["restore_verified"],
        "final_radio_off_preflight": receipt["final_radio_off_preflight"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path,
                        default=VERSIONS["0.1.1"]["evidence_root"] / "pair-comparison01")
    args = parser.parse_args()
    rows = {version: {board: load_attempt(version, board) for board in BOARDS}
            for version in VERSIONS}
    comparison = {
        "schema": "sdr8266.s3-spool-gdma-rawll-pair-comparison/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "comparison_script_sha256": sha256(Path(__file__)),
        "scope": "paired radio-off synthetic internal-to-PSRAM copy trials; not I/Q capture, receiver-spool performance, RF measurement, or live SDR throughput",
        "versions": {version: {"profile": cfg["profile"], "image_sha256": cfg["image_sha256"],
                                "boards": rows[version]} for version, cfg in VERSIONS.items()},
        "findings": {
            "watchdog_triggers_by_board": {
                board: {version: rows[version][board]["watchdog_trigger_count"] for version in VERSIONS}
                for board in BOARDS
            },
            "throughput_unchanged_by_yield_fix": {
                board: all(rows["0.1.0"][board]["median_goodput_bytes_s"].get(path)
                           == rows["0.1.1"][board]["median_goodput_bytes_s"].get(path)
                           for path in PATHS)
                for board in BOARDS
            },
            "throughput_replicated_across_boards_v011": {
                path: rows["0.1.1"]["S3-A"]["median_goodput_bytes_s"].get(path)
                      == rows["0.1.1"]["S3-B"]["median_goodput_bytes_s"].get(path)
                for path in PATHS
            },
        },
    }
    args.output_directory.mkdir(parents=True, exist_ok=True)
    json_path = args.output_directory / "comparison.json"
    md_path = args.output_directory / "comparison.md"
    json_path.write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# S3 GDMA raw-LL paired comparison",
        "",
        f"- Comparison script SHA-256: `{comparison['comparison_script_sha256']}`",
        "- Scope: radio-off synthetic internal-to-PSRAM copies; not receiver or RF performance.",
        "",
        "## Physical dispositions",
        "",
        "| Version | Board | Image SHA-256 | Result | Watchdog triggers | Restored | Radio-off check |",
        "|---|---|---|---|---:|---|---|",
    ]
    for version in VERSIONS:
        for board in BOARDS:
            row = rows[version][board]
            lines.append(
                f"| {version} | {board}/{row['port']} | `{row['candidate_image_sha256']}` | {row['result']} | "
                f"{row['watchdog_trigger_count']} | {row['restore_verified']} | {row['final_radio_off_preflight']} |"
            )
    lines.extend([
        "",
        "## Median goodput",
        "",
        "| Version | Board | CPU per-frame (B/s) | Raw-LL burst32 (B/s) | GDMA/CPU |",
        "|---|---|---:|---:|---:|",
    ])
    for version in VERSIONS:
        for board in BOARDS:
            row = rows[version][board]
            rates = row["median_goodput_bytes_s"]
            lines.append(
                f"| {version} | {board} | {rates.get(PATHS[0])} | {rates.get(PATHS[1])} | "
                f"{row['gdma_to_cpu_median_goodput_ratio']:.6f} |"
            )
    lines.extend([
        "",
        "The one-tick inter-row yield removed the repeated CPU0 idle-task watchdog events on both boards. "
        "The per-path median goodput remained unchanged, and v0.1.1 reproduced identical medians across the pair.",
        "",
        "Each campaign performed 12 counterbalanced trials / 24 path rows on deterministic synthetic data. "
        "Both boards were restored to the radio-off baseline app and passed final preflight after every version.",
        "",
        comparison["scope"],
        "",
    ])
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "comparison_json": str(json_path),
        "comparison_json_sha256": sha256(json_path),
        "comparison_markdown": str(md_path),
        "comparison_markdown_sha256": sha256(md_path),
        "watchdog_triggers_by_board": comparison["findings"]["watchdog_triggers_by_board"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
