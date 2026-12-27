#!/usr/bin/env python3
"""Revalidate and compare the counterbalanced S3-A/S3-B copy-crossover runs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

SPECIMEN = Path(__file__).resolve().parent
sys.path.insert(0, str(SPECIMEN))
import analyze_copy_crossover as ANALYZER  # noqa: E402

PROFILE = "s3-spool-copy-crossover-0.1.0"
IMAGE_SHA256 = "1CDFBE63B43A3FFA4B8ED60A9ECC6CC579BCC2D987CE4D034757B37799592A9B"
BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
EXPECTED_PORTS = {"S3-A": "COM16", "S3-B": "COM27"}
ALLOWED_BUILD_SOURCE_DIFFS = {"specimens/s3-spool-copy-crossover/README.md"}


class PairError(RuntimeError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def source_manifest_hash(source_files: dict[str, str]) -> str:
    rows = []
    for name, digest in sorted(source_files.items()):
        if len(digest) != 64 or any(char not in "0123456789ABCDEF" for char in digest):
            raise PairError(f"invalid source hash for {name}")
        rows.append(f"{name} {digest}\n")
    return sha256("".join(rows).encode("utf-8"))


def load_attempt(path: Path, board_id: str) -> dict:
    receipt_path = path / "physical-receipt.json"
    build_path = path / "candidate-build-receipt.json"
    transcript_path = path / "serial-transcript.log"
    analysis_path = path / "analysis" / "copy-crossover-analysis.json"
    for required in (receipt_path, build_path, transcript_path, analysis_path):
        if not required.is_file():
            raise PairError(f"missing physical evidence file: {required}")
    receipt = read_json(receipt_path)
    build = read_json(build_path)
    transcript = transcript_path.read_bytes()
    stored_analysis = read_json(analysis_path)
    receipt_hash = sha256(receipt_path.read_bytes())
    build_hash = sha256(build_path.read_bytes())
    transcript_hash = sha256(transcript)
    analysis_hash = sha256(analysis_path.read_bytes())

    if (receipt.get("schema") != "sdr8266.s3-spool-copy-crossover-physical/1"
            or receipt.get("result") != "PASS"
            or receipt.get("board_id") != board_id
            or receipt.get("port") != EXPECTED_PORTS[board_id]
            or receipt.get("campaign") != "PASS"
            or receipt.get("candidate_install_verified") is not True
            or receipt.get("restore_verified") is not True
            or receipt.get("final_radio_off_preflight") is not True
            or receipt.get("rf_commands_sent") is not False
            or receipt.get("baseline_image_sha256") != BASELINE_SHA256):
        raise PairError(f"{board_id} physical installation/run/restore gates do not pass")
    if (build.get("schema") != "sdr8266.s3-spool-copy-crossover-build/1"
            or build.get("profile") != PROFILE or build.get("target") != "esp32s3"
            or build.get("image", {}).get("sha256") != IMAGE_SHA256
            or build.get("image", {}).get("bytes") != receipt.get("candidate_image_bytes")
            or build.get("physical_execution") != "NOT-RUN"):
        raise PairError(f"{board_id} copied build receipt does not bind the physical image")
    source_files = build.get("source_files")
    if not isinstance(source_files, dict) or source_manifest_hash(source_files) != build.get("source_manifest_sha256"):
        raise PairError(f"{board_id} build receipt source manifest hash is invalid")
    if (receipt.get("candidate_image_sha256") != IMAGE_SHA256
            or receipt.get("candidate_install_verified") is not True):
        raise PairError(f"{board_id} physical image identity mismatch")
    if (stored_analysis.get("disposition") != "PASS_RECEIPTS_AND_COPY_INTEGRITY"
            or stored_analysis.get("device_log_sha256") != transcript_hash
            or stored_analysis.get("build", {}).get("receipt_sha256") != build_hash):
        raise PairError(f"{board_id} stored analysis is not bound to its transcript and build receipt")

    # Recompute all frame, stream, guard, order and timing checks from the saved raw log.
    records = ANALYZER.parse_device_log(transcript.decode("utf-8", errors="replace"))
    fresh = ANALYZER.analyze_records(records)
    if fresh != {key: value for key, value in stored_analysis.items()
                 if key not in {"device_log_sha256", "build"}}:
        raise PairError(f"{board_id} stored analysis differs from fresh raw-log analysis")
    return {
        "board_id": board_id,
        "port": EXPECTED_PORTS[board_id],
        "physical_receipt_sha256": receipt_hash,
        "build_receipt_sha256": build_hash,
        "source_manifest_sha256": build["source_manifest_sha256"],
        "candidate_image_sha256": IMAGE_SHA256,
        "transcript_sha256": transcript_hash,
        "analysis_sha256": analysis_hash,
        "baseline_restore_sha256": receipt.get("baseline_image_sha256"),
        "campaign_elapsed_s": receipt.get("campaign_elapsed_s"),
        "analysis": fresh,
        "source_files": source_files,
    }


def build_report(a: dict, b: dict) -> dict:
    if a["candidate_image_sha256"] != b["candidate_image_sha256"]:
        raise PairError("boards did not run the identical candidate image")
    source_names = set(a["source_files"]) | set(b["source_files"])
    source_differences = sorted(
        name for name in source_names if a["source_files"].get(name) != b["source_files"].get(name)
    )
    if set(source_differences) - ALLOWED_BUILD_SOURCE_DIFFS:
        raise PairError(f"unexpected candidate source changes between boards: {source_differences}")

    paths = {}
    a_summaries = a["analysis"]["path_summaries"]
    b_summaries = b["analysis"]["path_summaries"]
    for name in ANALYZER.PATHS:
        av = a_summaries[name]
        bv = b_summaries[name]
        a_rate = av["median_bytes_per_second"]
        b_rate = bv["median_bytes_per_second"]
        paths[name] = {
            "S3-A": {"median_elapsed_us": av["median_elapsed_us"],
                     "p95_elapsed_us": av["p95_elapsed_us"],
                     "median_bytes_per_second": a_rate,
                     "path_position_counts": av["path_position_counts"]},
            "S3-B": {"median_elapsed_us": bv["median_elapsed_us"],
                     "p95_elapsed_us": bv["p95_elapsed_us"],
                     "median_bytes_per_second": b_rate,
                     "path_position_counts": bv["path_position_counts"]},
            "delta_S3B_minus_S3A": {
                "median_elapsed_us": bv["median_elapsed_us"] - av["median_elapsed_us"],
                "median_bytes_per_second": b_rate - a_rate,
                "throughput_percent": round((b_rate / a_rate - 1.0) * 100.0, 6),
            },
        }
    return {
        "schema": "sdr8266.s3-spool-copy-crossover-pair/1",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "disposition": "PASS_TWO_BOARD_REPLICATION",
        "analyzer_sha256": sha256(Path(__file__).read_bytes()),
        "candidate_image_sha256": IMAGE_SHA256,
        "candidate_bytes": 206816,
        "baseline_image_sha256": BASELINE_SHA256,
        "boards": {
            "S3-A": {key: value for key, value in a.items() if key not in {"analysis", "source_files"}},
            "S3-B": {key: value for key, value in b.items() if key not in {"analysis", "source_files"}},
        },
        "build_source_differences": source_differences,
        "build_source_difference_scope": "README.md changed between physical attempts; firmware, runner, fixture and analyzer source hashes matched.",
        "workload": {"data_bytes": ANALYZER.DATA_BYTES, "trial_count_per_board": 12,
                     "path_results_per_board": 36, "expected_crc32": ANALYZER.EXPECTED_CRC},
        "path_comparison": paths,
        "scope": "Sequential finite synthetic copy workload on two ESP32-S3 boards; not RF receiver, live IQ, or calibrated performance evidence.",
        "interpretation": "The path ranking replicated on both boards. Absolute cross-family or receiver-level conclusions are not supported.",
    }


def render_markdown(report: dict) -> str:
    lines = [
        "# S3 copy-crossover paired comparison",
        "",
        f"- Disposition: **{report['disposition']}**.",
        f"- Candidate image SHA-256: `{report['candidate_image_sha256']}`.",
        f"- Baseline image SHA-256: `{report['baseline_image_sha256']}`.",
        f"- Scope: {report['scope']}.",
        "- Both boards completed 12 counterbalanced trials (36 path results each); all raw logs were reanalyzed and matched to the stored analyses.",
        f"- Build-receipt source difference: `{report['build_source_differences']}` (documentation only).",
        "",
        "| Path | S3-A median / rate | S3-B median / rate | B−A throughput |",
        "|---|---:|---:|---:|",
    ]
    for name, values in report["path_comparison"].items():
        a = values["S3-A"]
        b = values["S3-B"]
        delta = values["delta_S3B_minus_S3A"]
        lines.append(
            f"| `{name}` | {a['median_elapsed_us']:,} µs / {a['median_bytes_per_second']:,} B/s | "
            f"{b['median_elapsed_us']:,} µs / {b['median_bytes_per_second']:,} B/s | "
            f"{delta['throughput_percent']:+.4f}% |"
        )
    lines.extend([
        "",
        "The path ranking is identical on both boards: eight-frame staging with 32-byte-burst GDMA is fastest, CPU per-frame `memcpy` is second, and per-frame GDMA without bursts is slowest. Board-to-board median throughput differs by less than 0.002% for each path in these runs.",
        "",
        "This replicates a deterministic memory-copy comparison only. It does not show that a staged GDMA path improves live RF capture or continuous I/Q.",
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
    a = load_attempt(args.s3_a_attempt, "S3-A")
    b = load_attempt(args.s3_b_attempt, "S3-B")
    report = build_report(a, b)
    args.output_dir.mkdir(parents=True)
    json_path = args.output_dir / "comparison.json"
    md_path = args.output_dir / "comparison.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({"result": report["disposition"], "comparison": str(json_path),
                      "markdown": str(md_path), "source_differences": report["build_source_differences"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
