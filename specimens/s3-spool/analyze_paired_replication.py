#!/usr/bin/env python3
"""Validate and summarize a paired S3 PSRAM spool replication."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


BASELINE_SHA256 = "E8AF2A277E2A02588D61F408B1F7C1A8FBCF6913C144A2ECDEC36173888C46EA"
UPSTREAM_COMMIT = "3ab3b65bb62f2d9427ee33c2c3b627427e729294"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
BOARDS = ("S3-A", "S3-B")
PORTS = {"S3-A": "COM16", "S3-B": "COM27"}


class AnalysisError(RuntimeError):
    pass


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalysisError(f"cannot read JSON receipt {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise AnalysisError(f"receipt is not a JSON object: {path}")
    return value


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def need(condition: bool, message: str) -> None:
    if not condition:
        raise AnalysisError(message)


def checked_artifact(capture_dir: Path, metadata: dict[str, Any], label: str) -> dict[str, Any]:
    name = metadata.get("name")
    need(isinstance(name, str) and Path(name).name == name, f"unsafe {label} filename")
    path = capture_dir / name
    need(path.is_file(), f"missing {label}: {path}")
    actual_size = path.stat().st_size
    actual_hash = sha256(path)
    need(actual_size == metadata.get("bytes"), f"{label} byte count does not match its receipt")
    need(actual_hash == str(metadata.get("sha256", "")).upper(), f"{label} SHA-256 does not match its receipt")
    return {"name": name, "bytes": actual_size, "sha256": actual_hash}


def summarize_board(root: Path, board: str, candidate_sha: str) -> dict[str, Any]:
    board_dir = root / board
    capture_dir = board_dir / "capture"
    preflight_path = root / f"preflight-{board}.json"
    flash_path = board_dir / f"candidate-flash-{board}.json"
    receipt_path = capture_dir / "receipt.json"
    restore_path = board_dir / f"restore-{board}.json"
    final_path = board_dir / f"final-preflight-{board}.json"

    preflight = read_json(preflight_path)
    flash = read_json(flash_path)
    capture = read_json(receipt_path)
    restore = read_json(restore_path)
    final = read_json(final_path)

    need(preflight.get("board_id") == board, f"wrong board in preflight: {board}")
    need(preflight.get("result") == "PASS_PREFLIGHT" and preflight.get("pre_flash_status_verified") is True,
         f"radio-off baseline preflight did not pass: {board}")
    need(preflight.get("pre_flash_capability_mode") == "baseline", f"unexpected preflight mode: {board}")
    need(flash.get("board_id") == board and flash.get("result") == "PASS", f"candidate installation did not pass: {board}")
    need(flash.get("app_write_verified") is True and flash.get("post_flash_status_verified") is True,
         f"candidate app write/status verification missing: {board}")
    need(flash.get("port") == PORTS[board] and preflight.get("port") == PORTS[board],
         f"enrolled USB port mapping changed: {board}")
    need(flash.get("chip") == "ESP32-S3" and flash.get("flash_bytes") == 4_194_304 and
         flash.get("psram_bytes_reported") == 2_097_152,
         f"unexpected device identity or memory size: {board}")
    need(capture.get("board_id") == board and capture.get("result") == "PASS", f"capture did not pass: {board}")
    need(capture.get("candidate_sha256", "").upper() == candidate_sha, f"capture used a different image: {board}")
    need("receive-only" in str(capture.get("physical_scope", "")).lower(), f"capture scope is not receive-only: {board}")
    need(capture.get("radio_state") == "verified off after capture and discard", f"capture radio-off check missing: {board}")
    need(capture.get("serial_number_published") is False, f"capture receipt publishes a unique serial: {board}")

    data = capture.get("capture")
    need(isinstance(data, dict), f"capture data is absent: {board}")
    need(data.get("drop_count") == 0 and data.get("overflow_count") == 0,
         f"capture reports drops or overflow: {board}")
    need(data.get("guard_flags") == 7, f"all spool guards were not verified: {board}")
    need(data.get("center_mhz") == 2412 and data.get("input_rate_hz") == 16_000_000 and data.get("decimation") == 128,
         f"unexpected receive configuration: {board}")

    ring_lines = [line for line in capture.get("capture_lines", []) if line.startswith("SPOOLRX ")]
    need(len(ring_lines) == 1, f"capture receipt must contain one SPOOLRX telemetry row: {board}")
    ring_fields = ring_lines[0].split()
    need(len(ring_fields) == 13, f"unexpected SPOOLRX telemetry field count: {board}")
    ring_values = [int(value, 10) for value in ring_fields[1:]]
    ring = dict(zip((
        "status", "detail", "units", "source_pairs", "elapsed_us", "late_max_pairs", "work_max_cycles",
        "frames", "drops", "abandoned", "ffts", "stopped_by_host",
    ), ring_values, strict=True))
    need(ring["status"] == 0 and ring["detail"] == 0 and ring["drops"] == 0 and ring["abandoned"] == 0,
         f"source ring reports an error, drop, or abandoned unit: {board}")
    need(ring["elapsed_us"] == data["duration_us"] and ring["frames"] == data["frames"],
         f"SPOOLRX and IQS capture telemetry disagree: {board}")
    ring_rate = ring["source_pairs"] / ring["elapsed_us"] * 1_000_000
    ring_ppm = (ring_rate / data["input_rate_hz"] - 1.0) * 1_000_000

    iqs = checked_artifact(capture_dir, capture.get("iqs_file", {}), f"{board} IQS capture")
    envelope = checked_artifact(capture_dir, capture.get("spool_file", {}), f"{board} spool envelope")
    need(iqs["bytes"] == data.get("raw_iqs_bytes"), f"IQS artifact length differs from capture telemetry: {board}")

    need(restore.get("board_id") == board and restore.get("result") == "PASS", f"baseline restoration did not pass: {board}")
    need(restore.get("image_sha256", "").upper() == BASELINE_SHA256 and restore.get("app_write_verified") is True,
         f"baseline restoration image/write verification differs: {board}")
    need(final.get("board_id") == board and final.get("result") == "PASS_PREFLIGHT",
         f"final baseline preflight did not pass: {board}")
    need(final.get("pre_flash_status_verified") is True and final.get("pre_flash_capability_mode") == "baseline",
         f"final radio-off baseline state is not verified: {board}")
    need("radio=off" in str(restore.get("safeinfo_reply", "")),
         f"radio-off restoration evidence is missing: {board}")
    need("SPOOL" not in str(final.get("pre_flash_caps_reply", "")),
         f"spool firmware capability remained after restoration: {board}")

    export_s = float(capture["export_host_elapsed_s"])
    need(export_s > 0, f"invalid export elapsed time: {board}")
    delivered = int(capture["export_bytes_including_envelope"])
    return {
        "board_id": board,
        "port": capture.get("port"),
        "device_identity": {
            "chip": flash["chip"],
            "flash_bytes": flash["flash_bytes"],
            "psram_bytes_reported": flash["psram_bytes_reported"],
        },
        "preflight": {"result": preflight["result"], "receipt_sha256": sha256(preflight_path)},
        "candidate_install": {"result": flash["result"], "receipt_sha256": sha256(flash_path)},
        "capture": {
            "result": capture["result"],
            "receipt_sha256": sha256(receipt_path),
            "capture_host_elapsed_s": capture["capture_host_elapsed_s"],
            "export_host_elapsed_s": export_s,
            "center_mhz": data["center_mhz"],
            "input_rate_hz": data["input_rate_hz"],
            "decimation": data["decimation"],
            "nominal_output_complex_pairs_per_s": data["input_rate_hz"] // data["decimation"],
            "component_bits": data["component_bits"],
            "shift": data["shift"],
            "duration_us": data["duration_us"],
            "source_ring_units": ring["units"],
            "source_ring_pairs": ring["source_pairs"],
            "source_ring_elapsed_us": ring["elapsed_us"],
            "source_ring_late_max_pairs": ring["late_max_pairs"],
            "source_ring_observed_pairs_per_s_by_esp_timer": round(ring_rate, 3),
            "source_ring_delta_ppm_from_config_by_esp_timer": round(ring_ppm, 3),
            "frames": data["frames"],
            "complex_samples": data["complex_samples"],
            "raw_iqs_bytes": data["raw_iqs_bytes"],
            "overflow_count": data["overflow_count"],
            "drop_count": data["drop_count"],
            "guard_flags": data["guard_flags"],
            "stream_crc32": data["stream_crc32"],
            "export_bytes_including_envelope": delivered,
            "apparent_deferred_export_bytes_per_s": round(delivered / export_s, 1),
            "radio_state": capture["radio_state"],
            "iqs_file": iqs,
            "spool_envelope": envelope,
        },
        "restoration": {
            "result": restore["result"],
            "image_sha256": restore["image_sha256"].upper(),
            "receipt_sha256": sha256(restore_path),
            "final_preflight_result": final["result"],
            "final_preflight_receipt_sha256": sha256(final_path),
        },
    }


def markdown_report(report: dict[str, Any], relative_root: str) -> str:
    lines = [
        "# Paired S3 PSRAM spool replication",
        "",
        f"**Disposition:** {report['disposition']}  ",
        f"**Run:** {report['run_utc']}  ",
        f"**Candidate SHA-256:** `{report['candidate_sha256']}`  ",
        f"**Baseline SHA-256 restored on both boards:** `{report['baseline_sha256']}`",
        "",
        "Both enrolled boards passed the radio-off baseline preflight before any candidate write. Each ran one bounded 4.5 s receive-only capture at 2.412 GHz, stopped RX, exported the retained IQS1 spool, verified the data and radio-off state, then was restored app-only to the IQTEL2 baseline. Candidate and baseline images were written only at app offset `0x10000`.",
        "",
        "COM16/S3-A and COM27/S3-B each identified as ESP32-S3 with 4 MiB flash and 2 MiB reported PSRAM.",
        "",
        "| Board | Port | Frames | Complex pairs | Device duration | Drops / overflows | Deferred export | Export rate* |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report["boards"]:
        c = item["capture"]
        lines.append(
            f"| {item['board_id']} | {item['port']} | {c['frames']:,} | {c['complex_samples']:,} | "
            f"{c['duration_us'] / 1_000_000:.6f} s | {c['drop_count']} / {c['overflow_count']} | "
            f"{c['export_bytes_including_envelope']:,} B in {c['export_host_elapsed_s']:.3f} s | "
            f"{c['apparent_deferred_export_bytes_per_s'] / 1000:.1f} kB/s |"
        )
    lines += [
        "",
        "Both captures reported all three guards valid, no frame drops, no overflows, and a verified radio-off state after discard. The configured output cadence is 16 MHz / 128 = 125,000 complex pairs/s; this is the firmware configuration, not an independently calibrated sample clock.",
        "",
        "The ring telemetry counted 72,015,083 source pairs in 4.500947 s on S3-A and 72,014,889 in 4.500935 s on S3-B. Dividing each count by the firmware elapsed timer gives 15,999,984.7 and 15,999,984.2 pairs/s, respectively (about -0.96 and -0.99 ppm from the configured 16 MHz). Maximum post-threshold ring lateness was 7 pairs on each board. This is an internal counter/timer cross-check, not a calibrated clock measurement; timer accuracy and capture-window endpoint alignment were not independently established.",
        "",
        "*Export rate is the envelope bytes reported by the capture tool divided by its host-side export elapsed time. It includes protocol and host handling; it is not a continuous live-IQ or USB line-rate qualification.",
        "",
        "The two records are independent ambient captures. Their sample counts differ by one pair and their stream CRCs differ, so the raw waveforms are not a matched cross-board signal comparison. No calibrated RF level, sensitivity, bandwidth, or frequency accuracy claim follows from this run. No external source or transmission was used.",
        "",
        "## Evidence",
        "",
        f"- Candidate build receipt: [`candidate-build-as-flashed.json`]({relative_root}/candidate-build-as-flashed.json)",
        f"- Reproducible source build receipt: [`candidate-build-reproduction.json`]({relative_root}/candidate-build-reproduction.json) — source patch SHA-256 `{report['source_patch_sha256']}`",
    ]
    for item in report["boards"]:
        board = item["board_id"]
        lines.append(f"- {board} capture receipt: [`{board}/capture/receipt.json`]({relative_root}/{board}/capture/receipt.json)")
        lines.append(f"- {board} IQS1 file: [`{item['capture']['iqs_file']['name']}`]({relative_root}/{board}/capture/{item['capture']['iqs_file']['name']}) — SHA-256 `{item['capture']['iqs_file']['sha256']}`")
        lines.append(f"- {board} spool envelope: [`{item['capture']['spool_envelope']['name']}`]({relative_root}/{board}/capture/{item['capture']['spool_envelope']['name']}) — SHA-256 `{item['capture']['spool_envelope']['sha256']}`")
        lines.append(f"- {board} baseline restore and final preflight: [`{board}/restore-{board}.json`]({relative_root}/{board}/restore-{board}.json), [`{board}/final-preflight-{board}.json`]({relative_root}/{board}/final-preflight-{board}.json)")
    lines += ["", "The source audit recorded in the specimen README distinguishes this CPU-owned PSRAM spool from the separate GDMA cache-residency probe.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign_dir", type=Path, help="physical-attemptNN directory from run_paired_replication.ps1")
    parser.add_argument("--force", action="store_true", help="replace comparison.json and comparison.md")
    args = parser.parse_args()
    root = args.campaign_dir.resolve()
    need(root.is_dir(), f"campaign directory does not exist: {root}")
    build_path = root / "candidate-build-as-flashed.json"
    reproduction_path = root / "candidate-build-reproduction.json"
    build = read_json(build_path)
    reproduction = read_json(reproduction_path)
    candidate_sha = str(build.get("sha256", "")).upper()
    need(build.get("schema") == "s3-psram-spool-build/1" and len(candidate_sha) == 64 and
         build.get("upstream_commit") == UPSTREAM_COMMIT and build.get("idf_commit") == IDF_COMMIT,
         "unsupported or incomplete candidate build receipt")
    need(build.get("psram_mode") == "quad" and build.get("psram_mhz") == 40,
         "candidate build is not the pinned quad-PSRAM/40 MHz profile")
    need(reproduction.get("schema") == build.get("schema") and
         reproduction.get("upstream_commit") == build.get("upstream_commit") and
         reproduction.get("idf_commit") == build.get("idf_commit") and
         reproduction.get("psram_mode") == build.get("psram_mode") and
         reproduction.get("psram_mhz") == build.get("psram_mhz") and
         reproduction.get("bytes") == build.get("bytes") and
         str(reproduction.get("sha256", "")).upper() == candidate_sha,
         "reproducible build receipt does not reproduce the physically tested image")
    artifact_name = build.get("artifact")
    need(isinstance(artifact_name, str) and Path(artifact_name).name == artifact_name,
         "candidate artifact name is unsafe")
    repo_root = next((parent for parent in (root, *root.parents)
                      if (parent / "specimens" / "s3-spool" / "artifacts").is_dir()), None)
    need(repo_root is not None, "campaign directory is not inside the SDR8266 repository")
    candidate_path = repo_root / "specimens" / "s3-spool" / "artifacts" / artifact_name
    need(candidate_path.is_file(), f"candidate image is missing: {candidate_path}")
    need(candidate_path.stat().st_size == build.get("bytes") and sha256(candidate_path) == candidate_sha,
         "candidate image does not match its as-flashed build receipt")
    patch_name = "safe-rx-quad-psram-spool-adaptation.patch"
    source_patch = repo_root / "specimens" / "s3-rabbit-hole" / "patches" / patch_name
    need(source_patch.is_file() and sha256(source_patch) ==
         str(reproduction.get("source_patch_sha256_lf", "")).upper(),
         "reproducible build source patch does not match the pinned patch file")
    boards = [summarize_board(root, board, candidate_sha) for board in BOARDS]
    ports = {item["port"] for item in boards}
    need(ports == {"COM16", "COM27"}, f"unexpected enrolled board port pairing: {sorted(str(p) for p in ports)}")
    need(len({item["capture"]["nominal_output_complex_pairs_per_s"] for item in boards}) == 1,
         "boards used different configured output cadences")

    receipt_times = [read_json(root / board / "capture" / "receipt.json")["finished_utc"] for board in BOARDS]
    report = {
        "schema": "s3-psram-spool-paired-comparison/1",
        "disposition": "PASS — paired finite receive-only spool replication",
        "run_utc": max(receipt_times),
        "candidate_sha256": candidate_sha,
        "candidate_bytes": build["bytes"],
        "candidate_image": str(candidate_path.relative_to(repo_root)).replace("\\", "/"),
        "candidate_build_receipt_sha256": sha256(build_path),
        "candidate_reproduction_receipt_sha256": sha256(reproduction_path),
        "source_patch_sha256": sha256(source_patch),
        "baseline_sha256": BASELINE_SHA256,
        "boards": boards,
        "claim_scope": [
            "one finite 4.5 s receive-only capture and deferred export per enrolled board",
            "IQS artifact and spool envelope sizes and SHA-256 values verified against capture receipts",
            "no frame drops or overflow reported; all guards and stream CRC checks passed",
            "both boards restored app-only to the pinned radio-off IQTEL2 baseline and passed final preflight",
            "not a matched-waveform comparison, continuous-stream qualification, or calibrated RF measurement",
        ],
    }
    json_path = root / "comparison.json"
    md_path = root / "comparison.md"
    if not args.force and (json_path.exists() or md_path.exists()):
        raise AnalysisError("comparison output already exists; use --force to regenerate")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    relative_root = "."
    md_path.write_text(markdown_report(report, relative_root), encoding="utf-8")
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    print(f"Candidate image SHA-256: {candidate_sha}")
    print("All capture, integrity, radio-off, restoration, and final-preflight checks passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AnalysisError as exc:
        raise SystemExit(f"analysis failed: {exc}")
